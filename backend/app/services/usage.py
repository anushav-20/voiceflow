"""Usage metering, quota enforcement and usage-based billing maths.

Flow: every voice turn appends rows to the `usage_events` ledger (source of truth for invoices) and
increments a Redis counter (fast path for limit checks on every turn). If Redis loses a counter it is
re-warmed from the ledger, so limits survive a cache flush.
"""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..models import UsageEvent, User
from . import metrics
from .kv import get_kv
from .plans import Plan, get_plan

KINDS = ("voice_seconds", "tts_chars", "stt_seconds", "llm_tokens", "api_call")


class QuotaExceeded(Exception):
    def __init__(self, reason: str, message: str):
        super().__init__(message)
        self.reason, self.message = reason, message


def current_period(now: datetime | None = None) -> str:
    return (now or datetime.now(timezone.utc)).strftime("%Y-%m")


def _key(user_id: str, kind: str, period: str) -> str:
    return f"usage:{user_id}:{period}:{kind}"


async def record_usage(db: AsyncSession, user_id: str, kind: str, quantity: float, *, agent_id: str | None = None,
                       conversation_id: str | None = None, period: str | None = None) -> None:
    if quantity <= 0:
        return
    period = period or current_period()
    db.add(UsageEvent(user_id=user_id, agent_id=agent_id, conversation_id=conversation_id, kind=kind,
                      quantity=quantity, period=period))
    await db.flush()
    await get_kv().incrbyfloat(_key(user_id, kind, period), quantity)
    metrics.USAGE_UNITS.labels(kind).inc(quantity)


async def period_total(db: AsyncSession, user_id: str, kind: str, period: str | None = None) -> float:
    period = period or current_period()
    kv, key = get_kv(), _key(user_id, kind, period)
    cached = await kv.get(key)
    if cached is not None:
        return float(cached)
    total = (await db.execute(
        select(func.coalesce(func.sum(UsageEvent.quantity), 0.0)).where(
            UsageEvent.user_id == user_id, UsageEvent.kind == kind, UsageEvent.period == period)
    )).scalar_one()
    await kv.incrbyfloat(key, float(total))  # re-warm the cache from the ledger
    return float(total)


async def check_voice_quota(db: AsyncSession, user: User) -> None:
    plan = get_plan(user.plan)
    used_min = await period_total(db, user.id, "voice_seconds") / 60
    if used_min >= plan.hard_cap_minutes:
        metrics.QUOTA_REJECTIONS.labels("voice_minutes").inc()
        raise QuotaExceeded("voice_minutes", f"Monthly voice limit reached ({plan.hard_cap_minutes:.0f} min on the {plan.name} plan)")


async def acquire_conversation_slot(user: User) -> None:
    plan = get_plan(user.plan)
    kv, key = get_kv(), f"conc:{user.id}"
    n = await kv.incr(key)
    await kv.expire(key, 4 * 3600)  # self-heals if an instance dies without releasing
    if n > plan.max_concurrent:
        await kv.decr(key)
        metrics.QUOTA_REJECTIONS.labels("concurrency").inc()
        raise QuotaExceeded("concurrency", f"Concurrent conversation limit reached ({plan.max_concurrent} on the {plan.name} plan)")


async def release_conversation_slot(user_id: str) -> None:
    kv, key = get_kv(), f"conc:{user_id}"
    if await kv.decr(key) < 0:
        await kv.set(key, "0", ex=4 * 3600)


async def check_rate_limit(subject: str, plan: Plan) -> tuple[bool, int]:
    """Fixed-window limiter, one window per minute. Returns (allowed, remaining)."""
    window = int(datetime.now(timezone.utc).timestamp() // 60)
    kv, key = get_kv(), f"rl:{subject}:{window}"
    n = await kv.incr(key)
    if n == 1:
        await kv.expire(key, 70)
    return n <= plan.requests_per_minute, max(0, plan.requests_per_minute - n)


def compute_invoice(plan: Plan, voice_seconds: float) -> dict:
    """Usage-based billing: flat base fee + per-minute overage beyond the included minutes."""
    minutes = voice_seconds / 60
    overage_min = max(0.0, minutes - plan.included_voice_minutes) if plan.overage_cents_per_minute else 0.0
    overage_cents = round(overage_min * plan.overage_cents_per_minute)
    return {
        "plan": plan.key,
        "base_cents": plan.monthly_price_cents,
        "included_minutes": plan.included_voice_minutes,
        "used_minutes": round(minutes, 2),
        "overage_minutes": round(overage_min, 2),
        "overage_cents": overage_cents,
        "total_cents": plan.monthly_price_cents + overage_cents,
    }


async def usage_summary(db: AsyncSession, user: User) -> dict:
    plan = get_plan(user.plan)
    period = current_period()
    totals = {k: await period_total(db, user.id, k, period) for k in KINDS}
    invoice = compute_invoice(plan, totals["voice_seconds"])
    return {
        "period": period,
        "plan": plan.key,
        "totals": totals,
        "limits": {"voice_minutes": plan.hard_cap_minutes, "included_voice_minutes": plan.included_voice_minutes,
                   "max_agents": plan.max_agents, "max_concurrent": plan.max_concurrent,
                   "requests_per_minute": plan.requests_per_minute},
        "percent_of_included": round(100 * invoice["used_minutes"] / plan.included_voice_minutes, 1) if plan.included_voice_minutes else 0,
        "invoice_preview": invoice,
    }
