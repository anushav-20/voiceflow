import hashlib
import hmac
import json
import time


from conftest import make_admin, make_agent, register, run
from app.services.plans import PLANS
from app.services.usage import compute_invoice


def signed(payload: dict, secret="whsec_test"):
    body = json.dumps(payload)
    ts = int(time.time())
    sig = hmac.new(secret.encode(), f"{ts}.{body}".encode(), hashlib.sha256).hexdigest()
    return body, {"Stripe-Signature": f"t={ts},v1={sig}", "Content-Type": "application/json"}


def test_invoice_maths():
    pro = PLANS["pro"]
    assert compute_invoice(pro, 100 * 60)["total_cents"] == 2900  # within included minutes
    inv = compute_invoice(pro, 400 * 60)  # 100 minutes over at 12c
    assert inv["overage_minutes"] == 100 and inv["overage_cents"] == 1200 and inv["total_cents"] == 4100
    assert compute_invoice(PLANS["free"], 999 * 60)["overage_cents"] == 0  # free = hard cap, never billed


def test_checkout_mock_mode_and_confirm(client, auth):
    _, h = auth
    assert client.post("/api/billing/checkout", json={"plan": "pro"}, headers=h).json()["mock"] is True
    assert client.post("/api/billing/checkout", json={"plan": "enterprise"}, headers=h).status_code == 422
    assert client.post("/api/billing/mock-confirm", json={"plan": "pro"}, headers=h).json()["plan"] == "pro"
    assert client.get("/api/me", headers=h).json()["plan"] == "pro"
    assert len(client.get("/api/billing/plans").json()) == 3


def test_webhook_signature_and_idempotency(client, auth):
    _, h = auth
    uid = client.get("/api/me", headers=h).json()["id"]
    event = {"id": "evt_1", "type": "checkout.session.completed", "object": "event",
             "data": {"object": {"customer": "cus_1", "subscription": "sub_1", "metadata": {"user_id": uid, "plan": "scale"}}}}
    body, headers = signed(event)
    assert client.post("/api/billing/webhook", content=body, headers=headers).json() == {"result": "processed"}
    me = client.get("/api/me", headers=h).json()
    assert me["plan"] == "scale" and me["subscription_status"] == "active"
    assert client.post("/api/billing/webhook", content=body, headers=headers).json() == {"result": "duplicate"}

    bad_body, bad_headers = signed({**event, "id": "evt_2"}, secret="whsec_wrong")
    assert client.post("/api/billing/webhook", content=bad_body, headers=bad_headers).status_code == 400

    cancel = {"id": "evt_3", "type": "customer.subscription.deleted", "object": "event", "data": {"object": {"customer": "cus_1"}}}
    b, hd = signed(cancel)
    client.post("/api/billing/webhook", content=b, headers=hd)
    me = client.get("/api/me", headers=h).json()
    assert me["plan"] == "free" and me["subscription_status"] == "canceled"


def test_payment_failed_marks_past_due(client, auth):
    _, h = auth
    uid = client.get("/api/me", headers=h).json()["id"]
    for ev in (
        {"id": "e1", "type": "checkout.session.completed", "object": "event", "data": {"object": {"customer": "cus_9", "metadata": {"user_id": uid, "plan": "pro"}}}},
        {"id": "e2", "type": "invoice.payment_failed", "object": "event", "data": {"object": {"customer": "cus_9"}}},
    ):
        b, hd = signed(ev)
        client.post("/api/billing/webhook", content=b, headers=hd)
    assert client.get("/api/me", headers=h).json()["subscription_status"] == "past_due"


def test_usage_counters_rewarm_from_ledger(client, auth):
    from app.services import kv
    from app.db import session_factory
    from app.models import User
    from app.services.usage import period_total, record_usage
    from sqlalchemy import select

    _, h = auth

    async def go():
        async with session_factory()() as db:
            u = (await db.execute(select(User))).scalar_one()
            await record_usage(db, u.id, "voice_seconds", 90)
            await db.commit()
            kv.reset_kv()  # simulate a Redis flush
            return await period_total(db, u.id, "voice_seconds")
    assert run(go()) == 90
    assert client.get("/api/usage", headers=h).json()["totals"]["voice_seconds"] == 90


def test_report_usage_marks_rows_once(client, auth):
    from app.db import session_factory
    from app.models import UsageEvent, User
    from app.services import billing
    from app.services.usage import current_period
    from sqlalchemy import select

    _, h = auth

    async def go():
        async with session_factory()() as db:
            u = (await db.execute(select(User))).scalar_one()
            u.plan = "pro"
            db.add(UsageEvent(user_id=u.id, kind="voice_seconds", quantity=60 * 350, period=current_period()))
            await db.commit()
            first = await billing.report_usage(db)
            second = await billing.report_usage(db)
            return first, second
    first, second = run(go())
    assert first["rows_reported"] == 1 and second["rows_reported"] == 0


def test_admin_rbac_and_management(client, auth):
    _, h = auth
    assert client.get("/api/admin/stats", headers=h).status_code == 403
    _, bob = register(client, "bob@example.com")
    make_admin("ana@example.com")
    stats = client.get("/api/admin/stats", headers=h).json()
    assert stats["users"]["total"] == 2 and "providers" in stats
    bob_id = client.get("/api/me", headers=bob).json()["id"]
    r = client.patch(f"/api/admin/users/{bob_id}", json={"plan": "pro", "is_active": False}, headers=h)
    assert r.json()["plan"] == "pro" and r.json()["is_active"] is False
    assert client.get("/api/me", headers=bob).status_code == 401  # disabled users are locked out immediately
    my_id = client.get("/api/me", headers=h).json()["id"]
    assert client.patch(f"/api/admin/users/{my_id}", json={"role": "user"}, headers=h).status_code == 400
    assert client.get("/api/admin/audit", headers=h).json()[0]["action"] == "admin.user.update"
    assert client.get("/api/admin/users?q=bob", headers=h).json()["total"] == 1


def test_analytics_overview(client, auth):
    _, h = auth
    a = make_agent(client, h, first_message="Hi")
    c = client.post("/api/conversations", json={"agent_id": a["id"]}, headers=h).json()
    with client.websocket_connect(f"{c['ws_path']}?ticket={c['ws_ticket']}") as ws:
        for _ in range(4):
            ws.receive_json()
        ws.send_json({"type": "user_text", "text": "thanks"})
        while ws.receive_json()["type"] != "turn_complete":
            pass
        ws.send_json({"type": "end"})
        while ws.receive_json()["type"] != "closed":
            pass
    data = client.get("/api/analytics/overview?days=7", headers=h).json()
    assert data["conversations"] == 1 and data["completed"] == 1 and data["total_turns"] == 2
    assert data["latency_ms"]["samples"] == 2 and data["latency_ms"]["p95"] >= data["latency_ms"]["p50"]
    assert data["agents"][0]["id"] == a["id"]
    assert client.get(f"/api/analytics/agents/{a['id']}", headers=h).json()["conversations"] == 1


def test_metrics_endpoint_and_health(client, auth):
    assert client.get("/health").json() == {"status": "ok"}
    body = client.get("/metrics").text
    assert "vf_http_requests_total" in body and "vf_turn_seconds" in body


def test_s3_transcript_storage_roundtrip(monkeypatch):
    import asyncio

    import boto3
    from moto import mock_aws

    from app.config import get_settings
    from app.services import storage

    with mock_aws():
        boto3.client("s3", region_name="us-east-1").create_bucket(Bucket="vf-test")
        monkeypatch.setattr(get_settings(), "s3_bucket", "vf-test")

        async def go():
            key = storage.transcript_key("u1", "c1")
            await storage.put_json(key, {"messages": [{"role": "user", "text": "héllo"}]})
            return await storage.get_json(key), await storage.presigned_url(key)
        data, url = asyncio.run(go())
        assert data["messages"][0]["text"] == "héllo" and "vf-test" in url
