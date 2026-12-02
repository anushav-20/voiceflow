from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db import get_db
from ..deps import ApiError, require_admin
from ..models import Agent, AuditLog, Conversation, UsageEvent, User
from ..schemas import AdminUserPatch, AgentOut, UserOut
from ..services import metrics
from ..services.plans import PLANS
from ..services.usage import current_period
from .conversations import live_sessions

router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(require_admin)])


@router.get("/stats")
async def stats(db: AsyncSession = Depends(get_db)):
    day = datetime.now(timezone.utc) - timedelta(hours=24)
    users = (await db.execute(select(User))).scalars().all()
    plans = {k: sum(u.plan == k for u in users) for k in PLANS}
    mrr = sum(PLANS[u.plan].monthly_price_cents for u in users if u.subscription_status in ("active", "trialing"))
    period = current_period()
    voice = (await db.execute(select(func.coalesce(func.sum(UsageEvent.quantity), 0.0)).where(
        UsageEvent.kind == "voice_seconds", UsageEvent.period == period))).scalar_one()
    convs24 = (await db.execute(select(Conversation).where(Conversation.started_at >= day))).scalars().all()
    return {
        "users": {"total": len(users), "active": sum(u.is_active for u in users), "by_plan": plans},
        "agents": (await db.execute(select(func.count()).select_from(Agent))).scalar_one(),
        "mrr_cents": mrr,
        "voice_minutes_this_month": round(voice / 60, 1),
        "conversations_24h": len(convs24),
        "failed_24h": sum(c.status == "failed" for c in convs24),
        "live_conversations": len(live_sessions),
        "providers": metrics.provider_summary(),
        "recent_provider_errors": list(metrics.recent_errors)[:20],
    }


@router.get("/users")
async def users(q: str | None = Query(default=None, max_length=100), limit: int = Query(default=25, ge=1, le=100),
                offset: int = Query(default=0, ge=0), db: AsyncSession = Depends(get_db)):
    stmt = select(User)
    if q:
        stmt = stmt.where(User.email.ilike(f"%{q}%"))
    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await db.execute(stmt.order_by(User.created_at.desc()).limit(limit).offset(offset))).scalars().all()
    return {"total": total, "items": [UserOut.model_validate(r) for r in rows]}


@router.patch("/users/{user_id}", response_model=UserOut)
async def patch_user(user_id: str, body: AdminUserPatch, admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    user = await db.get(User, user_id)
    if not user:
        raise ApiError(404, "not_found", "User not found")
    changes = body.model_dump(exclude_unset=True)
    if user.id == admin.id and (changes.get("is_active") is False or changes.get("role") == "user"):
        raise ApiError(400, "self_lockout", "You cannot disable or demote yourself")
    for k, v in changes.items():
        setattr(user, k, v)
    db.add(AuditLog(actor_id=admin.id, action="admin.user.update", target=user.id, detail=changes))
    await db.commit()
    return user


@router.get("/agents", response_model=list[AgentOut])
async def all_agents(limit: int = Query(default=50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(Agent).order_by(Agent.created_at.desc()).limit(limit))).scalars().all()


@router.get("/live")
async def live():
    return [{"conversation_id": cid, "user_id": s.user_id, "turns": s.turns, "errors": s.errors} for cid, s in live_sessions.items()]


@router.get("/audit")
async def audit(limit: int = Query(default=50, ge=1, le=200), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(limit))).scalars().all()
    return [{"id": r.id, "actor_id": r.actor_id, "action": r.action, "target": r.target, "detail": r.detail, "at": r.created_at} for r in rows]
