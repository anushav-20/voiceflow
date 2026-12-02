import stripe
from fastapi import APIRouter, Depends, Header, Request
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_db
from ..deps import ApiError, get_current_user
from ..models import User
from ..schemas import CheckoutIn
from ..services import billing
from ..services.plans import PLANS
from ..services.usage import usage_summary

router = APIRouter(prefix="/api/billing", tags=["billing"])


@router.get("/plans")
async def plans():
    return [{"key": p.key, "name": p.name, "price_cents": p.monthly_price_cents, "included_voice_minutes": p.included_voice_minutes,
             "overage_cents_per_minute": p.overage_cents_per_minute, "max_agents": p.max_agents,
             "max_concurrent": p.max_concurrent, "requests_per_minute": p.requests_per_minute} for p in PLANS.values()]


@router.get("/status")
async def status(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    summary = await usage_summary(db, user)
    return {"plan": user.plan, "subscription_status": user.subscription_status, "stripe_mock": not billing.stripe_enabled(),
            "invoice_preview": summary["invoice_preview"]}


@router.post("/checkout")
async def checkout(body: CheckoutIn, user: User = Depends(get_current_user)):
    return await billing.create_checkout(user, body.plan)


@router.post("/portal")
async def portal(user: User = Depends(get_current_user)):
    return await billing.create_portal(user)


@router.post("/mock-confirm")
async def mock_confirm(body: CheckoutIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    """Development only: simulates a completed checkout when Stripe isn't configured."""
    if billing.stripe_enabled() or get_settings().env == "production":
        raise ApiError(404, "not_found", "Not available")
    user.plan, user.subscription_status = body.plan, "active"
    await db.commit()
    return {"plan": user.plan}


@router.post("/webhook")
async def webhook(request: Request, stripe_signature: str = Header(default=""), db: AsyncSession = Depends(get_db)):
    payload = await request.body()
    try:
        event = billing.verify_webhook(payload, stripe_signature)
    except (ValueError, stripe.SignatureVerificationError):
        raise ApiError(400, "bad_signature", "Invalid Stripe signature") from None
    return {"result": await billing.handle_event(db, event)}
