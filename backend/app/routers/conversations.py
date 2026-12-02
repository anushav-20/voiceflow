"""Conversation REST API + the real-time WebSocket voice endpoint."""
import asyncio
import base64
import binascii
import secrets

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import PlainTextResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..config import get_settings
from ..db import get_db, session_factory
from ..deps import ApiError, get_current_user
from ..models import Agent, Conversation, Message, ProviderKey, User
from ..schemas import ConversationCreate, ConversationDetail, ConversationOut, ConversationStarted
from ..security import decrypt_secret
from ..services import metrics, storage
from ..services.conversation import VoiceSession
from ..services.finalize import enqueue_finalize, mark_ended
from ..services.kv import get_kv
from ..services.providers import build_providers
from ..services.usage import (QuotaExceeded, acquire_conversation_slot, check_voice_quota,
                              release_conversation_slot)
from .agents import owned_agent

router = APIRouter(tags=["conversations"])
TICKET_TTL = 60
MAX_AUDIO_BYTES = 2_000_000
live_sessions: dict[str, VoiceSession] = {}  # conversation_id -> session (this instance)


async def _owned(db: AsyncSession, user: User, cid: str) -> Conversation:
    conv = await db.get(Conversation, cid)
    if conv is None or conv.user_id != user.id:
        raise ApiError(404, "not_found", "Conversation not found")
    return conv


async def _ticket(user_id: str, cid: str) -> str:
    ticket = secrets.token_urlsafe(24)
    await get_kv().set(f"wsticket:{ticket}", f"{user_id}:{cid}", ex=TICKET_TTL)  # one-time, 60 s
    return ticket


async def _user_providers(db: AsyncSession, user_id: str):
    rows = (await db.execute(select(ProviderKey).where(ProviderKey.user_id == user_id))).scalars().all()
    keys = {r.provider: decrypt_secret(r.ciphertext) for r in rows}
    return build_providers(keys.get("elevenlabs"), keys.get("openai"))


@router.post("/api/conversations", response_model=ConversationStarted, status_code=201)
async def start_conversation(body: ConversationCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    agent = await owned_agent(db, user, body.agent_id)
    if agent.status == "paused":
        raise ApiError(409, "agent_paused", "This agent is paused")
    try:
        await check_voice_quota(db, user)
    except QuotaExceeded as exc:
        raise ApiError(402, exc.reason, exc.message) from exc
    conv = Conversation(user_id=user.id, agent_id=agent.id)
    db.add(conv)
    await db.commit()
    providers = await _user_providers(db, user.id)
    return ConversationStarted(conversation=ConversationOut.model_validate(conv), ws_ticket=await _ticket(user.id, conv.id),
                               ws_path=f"/ws/conversations/{conv.id}", providers=providers.names, mocked=providers.mocked)


@router.post("/api/conversations/{cid}/ticket")
async def new_ticket(cid: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    conv = await _owned(db, user, cid)
    if conv.ended_at:
        raise ApiError(409, "ended", "Conversation already ended")
    return {"ws_ticket": await _ticket(user.id, cid), "ws_path": f"/ws/conversations/{cid}"}


@router.get("/api/conversations")
async def list_conversations(agent_id: str | None = None, status: str | None = None, q: str | None = Query(default=None, max_length=100),
                             limit: int = Query(default=25, ge=1, le=100), offset: int = Query(default=0, ge=0),
                             user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    stmt = select(Conversation).where(Conversation.user_id == user.id)
    if agent_id:
        stmt = stmt.where(Conversation.agent_id == agent_id)
    if status:
        stmt = stmt.where(Conversation.status == status)
    if q:
        like = f"%{q.replace('%', '').replace('_', '')}%"
        stmt = stmt.where(Conversation.id.in_(select(Message.conversation_id).where(Message.text.ilike(like))))
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.order_by(Conversation.started_at.desc()).limit(limit).offset(offset))).scalars().all()
    return {"total": total, "items": [ConversationOut.model_validate(r) for r in rows]}


@router.get("/api/conversations/{cid}", response_model=ConversationDetail)
async def get_conversation(cid: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    conv = (await db.execute(select(Conversation).where(Conversation.id == cid, Conversation.user_id == user.id)
                             .options(selectinload(Conversation.messages)))).scalar_one_or_none()
    if conv is None:
        raise ApiError(404, "not_found", "Conversation not found")
    return conv


@router.get("/api/conversations/{cid}/transcript")
async def transcript(cid: str, format: str = Query(default="json", pattern="^(json|txt)$"),
                     user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    conv = await _owned(db, user, cid)
    data = await storage.get_json(conv.transcript_key) if conv.transcript_key else None
    if data is None:  # not archived yet -> build from the database
        msgs = (await db.execute(select(Message).where(Message.conversation_id == cid).order_by(Message.seq))).scalars().all()
        data = {"conversation_id": cid, "messages": [{"seq": m.seq, "role": m.role, "text": m.text} for m in msgs]}
    if format == "txt":
        return PlainTextResponse("\n".join(f"{m['role'].upper()}: {m['text']}" for m in data["messages"]))
    return data


@router.post("/api/conversations/{cid}/end", response_model=ConversationOut)
async def end_conversation(cid: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    conv = await _owned(db, user, cid)
    if await mark_ended(cid):
        await enqueue_finalize(cid)
    await db.refresh(conv)
    return conv


@router.delete("/api/conversations/{cid}", status_code=204)
async def delete_conversation(cid: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await db.delete(await _owned(db, user, cid))
    await db.commit()


# ------------------------------------------------------------------ WebSocket
@router.websocket("/ws/conversations/{cid}")
async def voice_socket(ws: WebSocket, cid: str, ticket: str = Query(default="")):
    """Protocol (JSON text frames)

    client → server: {"type":"user_text","text"} | {"type":"user_audio","data":b64,"mime","duration_ms"} |
                     {"type":"interrupt"} | {"type":"end"} | {"type":"ping"}
    server → client: ready · transcript · agent_audio · turn_complete · degraded · error · ended · interrupted · closed · pong
    """
    s = get_settings()
    grant = await get_kv().getdel(f"wsticket:{ticket}") if ticket else None  # single use
    if not grant or grant.split(":", 1)[1] != cid:
        await ws.close(code=4401)
        return
    user_id = grant.split(":", 1)[0]

    if len(live_sessions) >= s.max_concurrent_conversations:  # per-instance back-pressure
        metrics.QUOTA_REJECTIONS.labels("instance_capacity").inc()
        await ws.close(code=4503)
        return

    async with session_factory()() as db:
        conv, user = await db.get(Conversation, cid), await db.get(User, user_id)
        agent = await db.get(Agent, conv.agent_id) if conv else None
        if not (conv and user and agent) or conv.user_id != user_id or conv.ended_at or not user.is_active:
            await ws.close(code=4404)
            return
        providers = await _user_providers(db, user_id)
        agent_cfg = {c.name: getattr(agent, c.name) for c in Agent.__table__.columns}

    try:
        await acquire_conversation_slot(user)
    except QuotaExceeded as exc:
        await ws.accept()
        await ws.send_json({"type": "error", "code": exc.reason, "message": exc.message, "fatal": True})
        await ws.close(code=4429)
        return

    await ws.accept()
    send_lock = asyncio.Lock()

    async def send(event: dict) -> None:
        async with send_lock:
            await ws.send_json(event)

    session = VoiceSession(conversation_id=cid, user_id=user_id, agent=agent_cfg, providers=providers, send=send)
    live_sessions[cid] = session
    metrics.ACTIVE_CONVERSATIONS.set(len(live_sessions))
    turn: asyncio.Task | None = None
    status = "completed"

    async def cancel_turn() -> None:
        nonlocal turn
        if turn and not turn.done():
            turn.cancel()  # barge-in: drop the in-flight reply
            await asyncio.gather(turn, return_exceptions=True)

    try:
        await send({"type": "ready", "agent": agent.name, "providers": providers.names, "mocked": providers.mocked})
        turn = asyncio.create_task(session.start())
        while not session.ended:
            try:
                msg = await asyncio.wait_for(ws.receive_json(), timeout=300)  # idle timeout
            except TimeoutError:
                await send({"type": "ended", "reason": "idle_timeout"})
                break
            kind = msg.get("type")
            if kind == "ping":
                await send({"type": "pong"})
            elif kind == "end":
                break
            elif kind == "interrupt":
                await cancel_turn()
                await send({"type": "interrupted"})
            elif kind == "user_text":
                await cancel_turn()
                turn = asyncio.create_task(session.handle_text(str(msg.get("text", ""))[:2000]))
            elif kind == "user_audio":
                try:
                    audio = base64.b64decode(msg.get("data", ""), validate=True)
                except (binascii.Error, ValueError):
                    await send({"type": "error", "code": "bad_audio", "message": "Invalid audio payload"})
                    continue
                if not audio or len(audio) > MAX_AUDIO_BYTES:
                    await send({"type": "error", "code": "bad_audio", "message": "Audio is empty or too large"})
                    continue
                await cancel_turn()
                turn = asyncio.create_task(session.handle_audio(audio, str(msg.get("mime", "audio/webm")), msg.get("duration_ms")))
            else:
                await send({"type": "error", "code": "unknown_type", "message": f"Unknown message type {kind!r}"})
    except WebSocketDisconnect:
        pass
    except Exception:  # noqa: BLE001 - never leak internals to the client; recover below
        status = "failed"
        metrics.QUOTA_REJECTIONS.labels("ws_exception").inc()
    finally:
        await cancel_turn()
        live_sessions.pop(cid, None)
        metrics.ACTIVE_CONVERSATIONS.set(len(live_sessions))
        await release_conversation_slot(user_id)
        if await mark_ended(cid, status):
            await enqueue_finalize(cid)
        try:  # tell the client the transcript/analytics are ready, then close
            await ws.send_json({"type": "closed", "status": status})
            await ws.close()
        except Exception:  # noqa: BLE001 - client already gone
            pass
