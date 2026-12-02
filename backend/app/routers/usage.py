"""Usage + analytics endpoints."""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import get_current_user
from ..models import Agent, Conversation, Message, UsageEvent, User
from ..services.analysis import percentile
from ..services.usage import usage_summary
from .agents import owned_agent

router = APIRouter(prefix="/api", tags=["usage"])


@router.get("/usage")
async def usage(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return await usage_summary(db, user)


@router.get("/usage/history")
async def usage_history(days: int = Query(default=30, ge=1, le=90), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    since = datetime.now(timezone.utc) - timedelta(days=days)
    rows = (await db.execute(select(UsageEvent).where(UsageEvent.user_id == user.id, UsageEvent.created_at >= since))).scalars().all()
    by_day: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for r in rows:
        by_day[r.created_at.strftime("%Y-%m-%d")][r.kind] += r.quantity
    return [{"date": d, **dict(v)} for d, v in sorted(by_day.items())]


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


async def _analytics(db: AsyncSession, user_id: str, days: int, agent_id: str | None = None) -> dict:
    since = datetime.now(timezone.utc) - timedelta(days=days)
    stmt = select(Conversation).where(Conversation.user_id == user_id, Conversation.started_at >= since)
    if agent_id:
        stmt = stmt.where(Conversation.agent_id == agent_id)
    convs = (await db.execute(stmt)).scalars().all()
    ids = [c.id for c in convs]
    latencies: list[float] = []
    if ids:
        latencies = [v for v in (await db.execute(select(Message.total_ms).where(
            Message.conversation_id.in_(ids), Message.role == "agent", Message.total_ms.is_not(None)))).scalars() if v]
    total = len(convs)
    finished = [c for c in convs if c.ended_at]
    series: dict[str, dict] = {}
    for c in convs:
        day = _aware(c.started_at).strftime("%Y-%m-%d")
        row = series.setdefault(day, {"date": day, "conversations": 0, "errors": 0, "minutes": 0.0})
        row["conversations"] += 1
        row["errors"] += c.error_count
        row["minutes"] += c.duration_seconds / 60
    resolved = [c for c in finished if c.resolved is not None]
    return {
        "days": days,
        "conversations": total,
        "completed": sum(c.status == "completed" for c in convs),
        "failed": sum(c.status == "failed" for c in convs),
        "active": sum(c.ended_at is None for c in convs),
        "total_turns": sum(c.turn_count for c in convs),
        "avg_duration_s": round(sum(c.duration_seconds for c in finished) / len(finished), 1) if finished else 0.0,
        "latency_ms": {"p50": round(percentile(latencies, 50)), "p95": round(percentile(latencies, 95)),
                       "p99": round(percentile(latencies, 99)), "samples": len(latencies)},
        "error_rate": round(sum(c.error_count for c in convs) / max(1, sum(c.turn_count for c in convs)), 4),
        "resolution_rate": round(sum(bool(c.resolved) for c in resolved) / len(resolved), 3) if resolved else None,
        "sentiment": {k: sum(c.sentiment == k for c in convs) for k in ("positive", "neutral", "negative")},
        "series": [series[d] for d in sorted(series)],
    }


@router.get("/analytics/overview")
async def overview(days: int = Query(default=30, ge=1, le=90), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    data = await _analytics(db, user.id, days)
    agents = (await db.execute(select(Agent).where(Agent.user_id == user.id))).scalars().all()
    data["agents"] = [{"id": a.id, "name": a.name, "status": a.status,
                       **{k: v for k, v in (await _analytics(db, user.id, days, a.id)).items()
                          if k in ("conversations", "latency_ms", "error_rate", "resolution_rate")}} for a in agents]
    return data


@router.get("/analytics/agents/{agent_id}")
async def agent_analytics(agent_id: str, days: int = Query(default=30, ge=1, le=90), user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await owned_agent(db, user, agent_id)
    return await _analytics(db, user.id, days, agent_id)
