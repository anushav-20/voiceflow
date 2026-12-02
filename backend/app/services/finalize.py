"""Ending, finalising and recovering conversations (called from the WebSocket handler and Celery)."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from ..db import session_factory
from ..models import Conversation, utcnow
from . import analysis, metrics, storage


async def mark_ended(conversation_id: str, status: str = "completed") -> bool:
    """Idempotently close a conversation. Returns True if this call performed the transition."""
    async with session_factory()() as db:
        conv = await db.get(Conversation, conversation_id)
        if conv is None or conv.ended_at is not None:
            return False
        conv.ended_at = utcnow()
        conv.status = status
        started = conv.started_at if conv.started_at.tzinfo else conv.started_at.replace(tzinfo=timezone.utc)
        conv.duration_seconds = max(0.0, (conv.ended_at - started).total_seconds())
        await db.commit()
        return True


async def finalize_conversation(conversation_id: str) -> dict:
    """Compute analytics, archive the transcript to object storage. Safe to run repeatedly (idempotent)."""
    async with session_factory()() as db:
        conv = (await db.execute(
            select(Conversation).where(Conversation.id == conversation_id).options(selectinload(Conversation.messages))
        )).scalar_one_or_none()
        if conv is None:
            return {"ok": False, "reason": "not_found"}
        if conv.ended_at is None:
            conv.ended_at, conv.status = utcnow(), "completed"
        msgs = [{"seq": m.seq, "role": m.role, "text": m.text, "total_ms": m.total_ms,
                 "at": m.created_at.isoformat()} for m in conv.messages]
        latencies = [m.total_ms for m in conv.messages if m.role == "agent" and m.total_ms]
        result = analysis.analyze(msgs)
        conv.avg_latency_ms = round(sum(latencies) / len(latencies), 1) if latencies else 0.0
        conv.p95_latency_ms = round(analysis.percentile(latencies, 95), 1)
        conv.summary, conv.sentiment, conv.resolved = result["summary"], result["sentiment"], result["resolved"]
        if conv.turn_count == 0 and conv.error_count > 0:
            conv.status = "failed"
        key = storage.transcript_key(conv.user_id, conv.id)
        await storage.put_json(key, {"conversation_id": conv.id, "agent_id": conv.agent_id,
                                     "started_at": conv.started_at.isoformat(), "messages": msgs, **result})
        conv.transcript_key = key
        await db.commit()
        metrics.CONVERSATIONS.labels(conv.status).inc()
        return {"ok": True, "status": conv.status, "turns": conv.turn_count}


async def reap_stale(max_age_minutes: int = 60) -> int:
    """Recovery for conversations whose server died mid-call: close and finalise them."""
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=max_age_minutes)
    async with session_factory()() as db:
        ids = [c.id for c in (await db.execute(select(Conversation).where(Conversation.ended_at.is_(None)))).scalars()
               if (c.started_at if c.started_at.tzinfo else c.started_at.replace(tzinfo=timezone.utc)) < cutoff]
    for cid in ids:
        await mark_ended(cid, "failed")
        await finalize_conversation(cid)
    return len(ids)


async def enqueue_finalize(conversation_id: str) -> None:
    """Hand off to Celery; if the broker is down, run inline so the transcript is never lost."""
    from ..config import get_settings

    if not get_settings().celery_eager:
        try:
            from worker.tasks import finalize_conversation_task

            finalize_conversation_task.delay(conversation_id)
            return
        except Exception:  # noqa: BLE001 - broker unavailable -> fall back to inline
            pass
    await finalize_conversation(conversation_id)
