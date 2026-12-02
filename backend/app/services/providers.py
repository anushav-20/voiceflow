"""Speech + LLM providers.

* `ElevenLabsSpeech`: real text-to-speech (`/v1/text-to-speech/{voice}`) and speech-to-text (`/v1/speech-to-text`).
* `OpenAIChat`: chat completions.
* `MockSpeech` / `MockLLM`: deterministic, offline stand-ins used when no key is configured, so the
  whole platform (including real-time audio playback in the browser) works with zero credentials.

Every network call goes through `call_provider` (timeout, retries, circuit breaker, metrics).
"""
import io
import math
import struct
import wave
from dataclasses import dataclass

import httpx

from ..config import get_settings
from .resilience import ProviderError, call_provider


@dataclass
class AudioResult:
    data: bytes
    mime: str
    duration_s: float


@dataclass
class LLMResult:
    text: str
    tokens_in: int
    tokens_out: int


def estimate_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _raise_for_status(resp: httpx.Response, provider: str) -> None:
    if resp.status_code < 400:
        return
    retryable = resp.status_code == 429 or resp.status_code >= 500
    raise ProviderError(f"{provider} HTTP {resp.status_code}: {resp.text[:200]}", retryable=retryable, status=resp.status_code)


# --------------------------------------------------------------------------- ElevenLabs
class ElevenLabsSpeech:
    name = "elevenlabs"

    def __init__(self, api_key: str, client: httpx.AsyncClient | None = None):
        s = get_settings()
        self._client = client or httpx.AsyncClient(base_url=s.elevenlabs_base_url, timeout=s.provider_timeout_seconds)
        self._headers = {"xi-api-key": api_key}

    async def tts(self, text: str, voice_id: str, model: str, language: str = "en") -> AudioResult:
        async def _do() -> AudioResult:
            resp = await self._client.post(
                f"/v1/text-to-speech/{voice_id}",
                params={"output_format": "mp3_44100_128"},
                headers=self._headers,
                json={"text": text, "model_id": model, "voice_settings": {"stability": 0.5, "similarity_boost": 0.75}},
            )
            _raise_for_status(resp, self.name)
            return AudioResult(resp.content, "audio/mpeg", len(resp.content) * 8 / 128_000)

        return await call_provider(self.name, "tts", _do)

    async def stt(self, audio: bytes, mime: str, model: str, language: str | None = None) -> str:
        async def _do() -> str:
            data = {"model_id": model}
            if language:
                data["language_code"] = language
            resp = await self._client.post(
                "/v1/speech-to-text",
                headers=self._headers,
                data=data,
                files={"file": ("audio", audio, mime)},
            )
            _raise_for_status(resp, self.name)
            return (resp.json().get("text") or "").strip()

        return await call_provider(self.name, "stt", _do)


# --------------------------------------------------------------------------- OpenAI
class OpenAIChat:
    name = "openai"

    def __init__(self, api_key: str, client: httpx.AsyncClient | None = None):
        s = get_settings()
        self._client = client or httpx.AsyncClient(base_url=s.openai_base_url, timeout=s.provider_timeout_seconds)
        self._headers = {"Authorization": f"Bearer {api_key}"}

    async def chat(self, messages: list[dict], model: str, temperature: float, max_tokens: int = 220) -> LLMResult:
        async def _do() -> LLMResult:
            resp = await self._client.post(
                "/v1/chat/completions",
                headers=self._headers,
                json={"model": model, "messages": messages, "temperature": temperature, "max_tokens": max_tokens},
            )
            _raise_for_status(resp, self.name)
            body = resp.json()
            usage = body.get("usage", {})
            text = body["choices"][0]["message"]["content"].strip()
            return LLMResult(text, usage.get("prompt_tokens", 0), usage.get("completion_tokens", estimate_tokens(text)))

        return await call_provider(self.name, "chat", _do)


# --------------------------------------------------------------------------- Mocks
def synth_wav(text: str) -> AudioResult:
    """A short, pleasant 'speaking' tone whose length scales with the text (valid 16 kHz WAV)."""
    rate = 16_000
    seconds = min(12.0, max(0.5, len(text) / 15))
    n = int(rate * seconds)
    frames = bytearray()
    for i in range(n):
        t = i / rate
        envelope = min(1.0, t * 20, (seconds - t) * 20) * (0.55 + 0.45 * math.sin(2 * math.pi * 3.5 * t))
        sample = 0.18 * envelope * (math.sin(2 * math.pi * 220 * t) + 0.5 * math.sin(2 * math.pi * 330 * t))
        frames += struct.pack("<h", int(sample * 32767))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    return AudioResult(buf.getvalue(), "audio/wav", seconds)


class MockSpeech:
    """Offline speech. STT convention: audio that starts with b'TEXT:' is read back as that text."""
    name = "mock-speech"

    async def tts(self, text: str, voice_id: str, model: str, language: str = "en") -> AudioResult:
        return synth_wav(text)

    async def stt(self, audio: bytes, mime: str, model: str, language: str | None = None) -> str:
        if audio.startswith(b"TEXT:"):
            return audio[5:].decode("utf-8", "replace").strip()
        return f"(mock transcript of {len(audio)} bytes of {mime or 'audio'})"


class MockLLM:
    name = "mock-llm"

    async def chat(self, messages: list[dict], model: str, temperature: float, max_tokens: int = 220) -> LLMResult:
        last_user = next((m["content"] for m in reversed(messages) if m["role"] == "user"), "")
        system = next((m["content"] for m in messages if m["role"] == "system"), "")
        persona = system.split(".")[0][:60] if system else "your assistant"
        if not last_user:
            text = "Hello! How can I help?"
        elif "?" in last_user:
            text = f"Good question. As {persona.lower()}, here is what I would suggest regarding: {last_user[:120]}"
        else:
            text = f"Got it. You said: {last_user[:120]}. What would you like to do next?"
        return LLMResult(text, sum(estimate_tokens(m["content"]) for m in messages), estimate_tokens(text))


@dataclass
class Providers:
    speech: object
    llm: object
    mocked: bool

    @property
    def names(self) -> dict[str, str]:
        return {"speech": self.speech.name, "llm": self.llm.name}  # type: ignore[attr-defined]


def build_providers(elevenlabs_key: str | None = None, openai_key: str | None = None) -> Providers:
    """Key precedence: the user's own key > the platform key > mock."""
    s = get_settings()
    el = elevenlabs_key or s.elevenlabs_api_key
    oa = openai_key or s.openai_api_key
    return Providers(
        speech=ElevenLabsSpeech(el) if el else MockSpeech(),
        llm=OpenAIChat(oa) if oa else MockLLM(),
        mocked=not (el and oa),
    )
