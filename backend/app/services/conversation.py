"""The real-time voice pipeline for one conversation: audio in → STT → LLM → TTS → audio out."""
import base64
import time
from collections.abc import Awaitable, Callable

from sqlalchemy import update

from ..db import session_factory
from ..models import Conversation, Message, User
from . import metrics
from .providers import Providers, estimate_tokens
from .resilience import ProviderError
from .usage import QuotaExceeded, check_voice_quota, record_usage

Send = Callable[[dict], Awaitable[None]]
HISTORY_TURNS = 12  # keep the LLM context (and cost) bounded


class VoiceSession:
    def __init__(self, *, conversation_id: str, user_id: str, agent: dict, providers: Providers, send: Send):
        self.cid, self.user_id, self.agent, self.p, self.send = conversation_id, user_id, agent, providers, send
        self.history: list[dict] = []
        self.seq = 0
        self.turns = 0
        self.errors = 0
        self.ended = False

    # ------------------------------------------------------------------ public entry points
    async def start(self) -> None:
        first = self.agent["first_message"]
        if first:
            await self._speak(first, record_user=None, stt_ms=None, llm_ms=0.0, t0=time.perf_counter(), tokens=0)

    async def handle_text(self, text: str, *, audio_seconds: float | None = None, stt_ms: float | None = None,
                          t0: float | None = None) -> None:
        text = text.strip()
        if not text or self.ended:
            return
        t0 = t0 or time.perf_counter()
        try:
            async with session_factory()() as db:
                user = await db.get(User, self.user_id)
                await check_voice_quota(db, user)
        except QuotaExceeded as exc:
            await self.send({"type": "error", "code": "quota_exceeded", "message": exc.message, "fatal": True})
            self.ended = True
            return

        await self.send({"type": "transcript", "role": "user", "text": text})
        self.history.append({"role": "user", "content": text})
        llm_start = time.perf_counter()
        try:
            messages = [{"role": "system", "content": self.agent["system_prompt"]}] + self.history[-HISTORY_TURNS * 2:]
            result = await self.p.llm.chat(messages, self.agent["llm_model"], self.agent["temperature"])
        except ProviderError as exc:
            self.errors += 1
            self.history.pop()
            await self._flag_error()
            await self.send({"type": "error", "code": "llm_unavailable", "message": "The assistant is temporarily unavailable. Please try again.",
                             "recoverable": True, "detail": str(exc)[:160]})
            return
        llm_ms = (time.perf_counter() - llm_start) * 1000
        metrics.TURN_LATENCY.labels("llm").observe(llm_ms / 1000)
        await self._speak(result.text, record_user=text, stt_ms=stt_ms, llm_ms=llm_ms, t0=t0,
                          tokens=result.tokens_in + result.tokens_out, user_audio_s=audio_seconds)

    async def handle_audio(self, audio: bytes, mime: str, duration_ms: float | None = None) -> None:
        t0 = time.perf_counter()
        try:
            text = await self.p.speech.stt(audio, mime, self.agent["stt_model"], self.agent["language"])
        except ProviderError as exc:
            self.errors += 1
            await self._flag_error()
            await self.send({"type": "error", "code": "stt_unavailable", "message": "Couldn't hear that. Please try again or type your message.",
                             "recoverable": True, "detail": str(exc)[:160]})
            return
        stt_ms = (time.perf_counter() - t0) * 1000
        metrics.TURN_LATENCY.labels("stt").observe(stt_ms / 1000)
        seconds = duration_ms / 1000 if duration_ms else None
        await self.handle_text(text, audio_seconds=seconds, stt_ms=stt_ms, t0=t0)

    # ------------------------------------------------------------------ internals
    async def _speak(self, text: str, *, record_user: str | None, stt_ms: float | None, llm_ms: float,
                     t0: float, tokens: int, user_audio_s: float | None = None) -> None:
        self.history.append({"role": "assistant", "content": text})
        await self.send({"type": "transcript", "role": "agent", "text": text})
        tts_start = time.perf_counter()
        agent_audio_s, tts_ms = 0.0, None
        try:
            audio = await self.p.speech.tts(text, self.agent["voice_id"], self.agent["tts_model"], self.agent["language"])
            tts_ms = (time.perf_counter() - tts_start) * 1000
            metrics.TURN_LATENCY.labels("tts").observe(tts_ms / 1000)
            agent_audio_s = audio.duration_s
            await self.send({"type": "agent_audio", "mime": audio.mime, "duration_s": round(audio.duration_s, 2),
                             "data": base64.b64encode(audio.data).decode()})
        except ProviderError as exc:  # graceful degradation: the text reply was already delivered
            self.errors += 1
            await self._flag_error()
            await self.send({"type": "degraded", "reason": "tts_unavailable", "message": "Voice is unavailable; continuing in text.",
                             "detail": str(exc)[:160]})
        total_ms = (time.perf_counter() - t0) * 1000
        metrics.TURN_LATENCY.labels("total").observe(total_ms / 1000)
        await self._persist(record_user, text, stt_ms, llm_ms, tts_ms, total_ms, tokens, agent_audio_s, user_audio_s)
        self.turns += 1
        await self.send({"type": "turn_complete", "turn": self.turns, "latency_ms": round(total_ms),
                         "stt_ms": round(stt_ms) if stt_ms else None, "llm_ms": round(llm_ms), "tts_ms": round(tts_ms) if tts_ms else None})
        if self.turns >= self.agent["max_turns"]:
            await self.send({"type": "ended", "reason": "max_turns"})
            self.ended = True

    async def _persist(self, user_text, agent_text, stt_ms, llm_ms, tts_ms, total_ms, tokens, agent_audio_s, user_audio_s) -> None:
        user_s = user_audio_s if user_audio_s is not None else (len(user_text.split()) / 2.5 if user_text else 0.0)
        async with session_factory()() as db:
            if user_text is not None:
                self.seq += 1
                db.add(Message(conversation_id=self.cid, seq=self.seq, role="user", text=user_text, stt_ms=stt_ms))
            self.seq += 1
            db.add(Message(conversation_id=self.cid, seq=self.seq, role="agent", text=agent_text,
                           llm_ms=llm_ms, tts_ms=tts_ms, total_ms=total_ms))
            await db.execute(update(Conversation).where(Conversation.id == self.cid).values(
                turn_count=Conversation.turn_count + 1))
            kw = {"agent_id": self.agent["id"], "conversation_id": self.cid}
            await record_usage(db, self.user_id, "voice_seconds", agent_audio_s + user_s, **kw)
            await record_usage(db, self.user_id, "tts_chars", len(agent_text) if tts_ms is not None else 0, **kw)
            await record_usage(db, self.user_id, "stt_seconds", user_s if stt_ms else 0, **kw)
            await record_usage(db, self.user_id, "llm_tokens", tokens or estimate_tokens(agent_text), **kw)
            await db.commit()

    async def _flag_error(self) -> None:
        async with session_factory()() as db:
            await db.execute(update(Conversation).where(Conversation.id == self.cid).values(
                error_count=Conversation.error_count + 1))
            await db.commit()
