"""Stripe subscriptions + metered usage reporting.

Without STRIPE_SECRET_KEY the module runs in *mock mode*: checkout returns a local URL that the
frontend can confirm (development only), so the whole billing flow is demoable without Stripe.
Webhooks are always signature-verified (`stripe.Webhook.construct_event`) and idempotent.
"""
import asyncio

import stripe
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import UsageEvent, User, WebhookEvent
from .plans import PLANS, get_plan
from .usage import compute_invoice, current_period


def stripe_enabled() -> bool:
    return bool(get_settings().stripe_secret_key)


def _price_for(plan: str) -> str:
    s = get_settings()
    return {"pro": s.stripe_price_pro, "scale": s.stripe_price_scale}[plan]


async def create_checkout(user: User, plan: str) -> dict:
    s = get_settings()
    if plan not in ("pro", "scale"):
        raise ValueError("plan must be 'pro' or 'scale'")
    if not stripe_enabled():
        return {"url": f"{s.app_url}/billing?mock_checkout={plan}", "mock": True}
    stripe.api_key = s.stripe_secret_key
    session = await asyncio.to_thread(lambda: stripe.checkout.Session.create(
        mode="subscription",
        line_items=[{"price": _price_for(plan), "quantity": 1}],
        customer=user.stripe_customer_id or None,
        customer_email=None if user.stripe_customer_id else user.email,
        client_reference_id=user.id,
        metadata={"user_id": user.id, "plan": plan},
        success_url=f"{s.app_url}/billing?checkout=success",
        cancel_url=f"{s.app_url}/billing?checkout=cancelled",
    ))
    return {"url": session.url, "mock": False}


async def create_portal(user: User) -> dict:
    s = get_settings()
    if not stripe_enabled() or not user.stripe_customer_id:
        return {"url": f"{s.app_url}/billing", "mock": True}
    stripe.api_key = s.stripe_secret_key
    portal = await asyncio.to_thread(lambda: stripe.billing_portal.Session.create(
        customer=user.stripe_customer_id, return_url=f"{s.app_url}/billing"))
    return {"url": portal.url, "mock": False}


def verify_webhook(payload: bytes, signature: str) -> dict:
    """Raises stripe.SignatureVerificationError / ValueError on a bad signature or payload."""
    stripe.Webhook.construct_event(payload, signature, get_settings().stripe_webhook_secret)  # verifies HMAC + timestamp
    import json

    return json.loads(payload)


async def handle_event(db: AsyncSession, event: dict) -> str:
    """Apply a verified Stripe event. Idempotent: replays are acknowledged and ignored."""
    if await db.get(WebhookEvent, event["id"]):
        return "duplicate"
    db.add(WebhookEvent(id=event["id"], type=event["type"]))
    obj = event["data"]["object"]
    kind = event["type"]

    if kind == "checkout.session.completed":
        user = await db.get(User, (obj.get("metadata") or {}).get("user_id") or obj.get("client_reference_id"))
        plan = (obj.get("metadata") or {}).get("plan")
        if user and plan in PLANS:
            user.plan, user.subscription_status = plan, "active"
            user.stripe_customer_id = obj.get("customer") or user.stripe_customer_id
            user.stripe_subscription_id = obj.get("subscription") or user.stripe_subscription_id
    elif kind in ("customer.subscription.updated", "customer.subscription.deleted"):
        user = (await db.execute(select(User).where(User.stripe_customer_id == obj.get("customer")))).scalar_one_or_none()
        if user:
            status = "canceled" if kind.endswith("deleted") else obj.get("status", "active")
            user.subscription_status = status
            if status in ("canceled", "unpaid", "incomplete_expired"):
                user.plan = "free"
    elif kind == "invoice.payment_failed":
        user = (await db.execute(select(User).where(User.stripe_customer_id == obj.get("customer")))).scalar_one_or_none()
        if user:
            user.subscription_status = "past_due"
    await db.commit()
    return "processed"


def _send_meter_event(customer_id: str, identifier: str, minutes: int) -> None:
    stripe.api_key = get_settings().stripe_secret_key
    stripe.billing.MeterEvent.create(event_name="voice_minutes", identifier=identifier,
                                     payload={"stripe_customer_id": customer_id, "value": str(minutes)})


async def report_usage(db: AsyncSession) -> dict:
    """Push overage minutes to Stripe as meter events. Marks rows reported only after success (at-least-once,
    with an idempotency identifier per user/period so retries never double-bill)."""
    period = current_period()
    users = (await db.execute(select(User).where(User.plan != "free"))).scalars().all()
    reported = 0
    for user in users:
        rows = (await db.execute(select(UsageEvent).where(
            UsageEvent.user_id == user.id, UsageEvent.kind == "voice_seconds",
            UsageEvent.period == period, UsageEvent.reported_to_stripe.is_(False)))).scalars().all()
        if not rows:
            continue
        total = (await db.execute(select(func.coalesce(func.sum(UsageEvent.quantity), 0.0)).where(
            UsageEvent.user_id == user.id, UsageEvent.kind == "voice_seconds", UsageEvent.period == period))).scalar_one()
        overage_min = compute_invoice(get_plan(user.plan), total)["overage_minutes"]
        if stripe_enabled() and user.stripe_customer_id and overage_min > 0:
            ident = f"{user.id}-{period}-{len(rows)}-{rows[-1].id}"
            await asyncio.to_thread(_send_meter_event, user.stripe_customer_id, ident, round(overage_min))
        for r in rows:
            r.reported_to_stripe = True
        reported += len(rows)
    await db.commit()
    return {"users": len(users), "rows_reported": reported}
