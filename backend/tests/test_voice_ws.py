import base64
import io
import wave

import pytest

from conftest import make_agent, register, run


def start(client, headers, agent_id):
    r = client.post("/api/conversations", json={"agent_id": agent_id}, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def hang_up(ws):
    ws.send_json({"type": "end"})
    return drain_until(ws, "closed")  # server finalises before sending 'closed'


def drain_until(ws, kind, limit=20):
    seen = []
    for _ in range(limit):
        msg = ws.receive_json()
        seen.append(msg)
        if msg["type"] == kind:
            return seen
    raise AssertionError(f"never saw {kind}: {seen}")


def test_full_voice_conversation(client, auth):
    _, h = auth
    agent = make_agent(client, h, first_message="Welcome to Acme!")
    conv = start(client, h, agent["id"])
    assert conv["mocked"] is True

    with client.websocket_connect(f"{conv['ws_path']}?ticket={conv['ws_ticket']}") as ws:
        assert ws.receive_json()["type"] == "ready"
        greeting = drain_until(ws, "turn_complete")
        assert [m for m in greeting if m["type"] == "transcript"][0]["text"] == "Welcome to Acme!"
        audio = next(m for m in greeting if m["type"] == "agent_audio")
        with wave.open(io.BytesIO(base64.b64decode(audio["data"]))) as w:  # mock TTS returns a real WAV
            assert w.getframerate() == 16000 and w.getnframes() > 0

        ws.send_json({"type": "user_text", "text": "What are your opening hours?"})
        events = drain_until(ws, "turn_complete")
        kinds = [e["type"] for e in events]
        assert kinds == ["transcript", "transcript", "agent_audio", "turn_complete"]
        done = events[-1]
        assert done["latency_ms"] >= 0 and done["llm_ms"] is not None and done["tts_ms"] is not None

        # audio in -> STT -> LLM -> TTS (mock STT reads 'TEXT:' payloads)
        ws.send_json({"type": "user_audio", "mime": "audio/webm", "duration_ms": 1200,
                      "data": base64.b64encode(b"TEXT:thanks, that works").decode()})
        events = drain_until(ws, "turn_complete")
        assert events[0] == {"type": "transcript", "role": "user", "text": "thanks, that works"}
        hang_up(ws)

    detail = client.get(f"/api/conversations/{conv['conversation']['id']}", headers=h).json()
    assert detail["status"] == "completed" and detail["turn_count"] == 3
    assert [m["role"] for m in detail["messages"]] == ["agent", "user", "agent", "user", "agent"]
    assert detail["sentiment"] == "positive" and detail["resolved"] is True  # finalised (Celery eager in tests)
    assert detail["avg_latency_ms"] > 0

    txt = client.get(f"/api/conversations/{detail['id']}/transcript?format=txt", headers=h).text
    assert "USER: What are your opening hours?" in txt and txt.startswith("AGENT: Welcome to Acme!")
    usage = client.get("/api/usage", headers=h).json()
    assert usage["totals"]["voice_seconds"] > 0 and usage["totals"]["llm_tokens"] > 0 and usage["totals"]["tts_chars"] > 0


def test_ticket_is_single_use_and_bound_to_conversation(client, auth):
    _, h = auth
    a = make_agent(client, h)
    c1, c2 = start(client, h, a["id"]), start(client, h, a["id"])
    with client.websocket_connect(f"{c1['ws_path']}?ticket={c1['ws_ticket']}") as ws:
        assert ws.receive_json()["type"] == "ready"
        hang_up(ws)
    with pytest.raises(Exception):  # reused ticket
        with client.websocket_connect(f"{c1['ws_path']}?ticket={c1['ws_ticket']}") as ws:
            ws.receive_json()
    with pytest.raises(Exception):  # ticket for another conversation
        with client.websocket_connect(f"{c2['ws_path']}?ticket={c2['ws_ticket'][:-1]}x") as ws:
            ws.receive_json()


def test_concurrent_conversation_limit(client, auth):
    _, h = auth  # free plan: 1 concurrent conversation
    a = make_agent(client, h)
    c1, c2 = start(client, h, a["id"]), start(client, h, a["id"])
    with client.websocket_connect(f"{c1['ws_path']}?ticket={c1['ws_ticket']}") as ws1:
        assert ws1.receive_json()["type"] == "ready"
        with client.websocket_connect(f"{c2['ws_path']}?ticket={c2['ws_ticket']}") as ws2:
            err = ws2.receive_json()
            assert err["type"] == "error" and err["code"] == "concurrency" and err["fatal"]
        hang_up(ws1)
    # slot released after the first call ends -> a new connection works
    c3 = client.post(f"/api/conversations/{c2['conversation']['id']}/ticket", headers=h).json()
    with client.websocket_connect(f"{c3['ws_path']}?ticket={c3['ws_ticket']}") as ws3:
        assert ws3.receive_json()["type"] == "ready"
        hang_up(ws3)


def test_voice_minutes_quota_enforced(client, auth):
    from app.db import session_factory
    from app.models import UsageEvent, User
    from sqlalchemy import select
    from app.services.usage import current_period

    _, h = auth
    a = make_agent(client, h)

    async def burn():
        async with session_factory()() as db:
            u = (await db.execute(select(User))).scalar_one()
            db.add(UsageEvent(user_id=u.id, kind="voice_seconds", quantity=601, period=current_period()))
            await db.commit()
    run(burn())  # free plan includes 10 minutes = 600 s
    r = client.post("/api/conversations", json={"agent_id": a["id"]}, headers=h)
    assert r.status_code == 402 and r.json()["error"]["code"] == "voice_minutes"


def test_paused_agent_cannot_start(client, auth):
    _, h = auth
    a = make_agent(client, h)
    client.post(f"/api/agents/{a['id']}/pause", headers=h)
    assert client.post("/api/conversations", json={"agent_id": a["id"]}, headers=h).status_code == 409


def test_bad_audio_and_unknown_messages_do_not_kill_the_call(client, auth):
    _, h = auth
    a = make_agent(client, h, first_message="")
    c = start(client, h, a["id"])
    with client.websocket_connect(f"{c['ws_path']}?ticket={c['ws_ticket']}") as ws:
        assert ws.receive_json()["type"] == "ready"
        ws.send_json({"type": "user_audio", "data": "!!!not-base64!!!"})
        assert ws.receive_json()["code"] == "bad_audio"
        ws.send_json({"type": "dance"})
        assert ws.receive_json()["code"] == "unknown_type"
        ws.send_json({"type": "ping"})
        assert ws.receive_json()["type"] == "pong"
        hang_up(ws)


def test_tts_outage_degrades_to_text_and_llm_outage_is_recoverable(client, auth, monkeypatch):
    from app.services.providers import MockLLM, MockSpeech, Providers
    from app.services.resilience import ProviderError

    class BrokenSpeech(MockSpeech):
        async def tts(self, *a, **k):
            raise ProviderError("tts down", retryable=False)

    class FlakyLLM(MockLLM):
        calls = 0

        async def chat(self, *a, **k):
            FlakyLLM.calls += 1
            if FlakyLLM.calls == 1:
                raise ProviderError("llm down")
            return await super().chat(*a, **k)

    monkeypatch.setattr("app.routers.conversations.build_providers",
                        lambda *a, **k: Providers(speech=BrokenSpeech(), llm=FlakyLLM(), mocked=True))
    _, h = auth
    a = make_agent(client, h, first_message="")
    c = start(client, h, a["id"])
    with client.websocket_connect(f"{c['ws_path']}?ticket={c['ws_ticket']}") as ws:
        ws.receive_json()
        ws.send_json({"type": "user_text", "text": "hello"})
        err = ws.receive_json()  # transcript of the user message comes first
        while err["type"] != "error":
            err = ws.receive_json()
        assert err["code"] == "llm_unavailable" and err["recoverable"]
        ws.send_json({"type": "user_text", "text": "hello again"})
        events = drain_until(ws, "turn_complete")
        kinds = [e["type"] for e in events]
        assert "degraded" in kinds and "agent_audio" not in kinds  # text delivered, voice degraded
        assert [e for e in events if e["type"] == "transcript" and e["role"] == "agent"]
        hang_up(ws)
    detail = client.get(f"/api/conversations/{c['conversation']['id']}", headers=h).json()
    assert detail["error_count"] == 2 and detail["turn_count"] == 1


def test_stale_conversations_are_reaped(client, auth):
    from datetime import datetime, timedelta, timezone

    from app.db import session_factory
    from app.models import Conversation
    from app.services.finalize import reap_stale

    _, h = auth
    a = make_agent(client, h)
    c = start(client, h, a["id"])

    async def age_and_reap():
        async with session_factory()() as db:
            conv = await db.get(Conversation, c["conversation"]["id"])
            conv.started_at = datetime.now(timezone.utc) - timedelta(hours=3)
            await db.commit()
        return await reap_stale(60)
    assert run(age_and_reap()) == 1
    detail = client.get(f"/api/conversations/{c['conversation']['id']}", headers=h).json()
    assert detail["status"] == "failed" and detail["ended_at"]


def test_history_search_filter_and_isolation(client, auth):
    _, h = auth
    a = make_agent(client, h)
    c = start(client, h, a["id"])
    with client.websocket_connect(f"{c['ws_path']}?ticket={c['ws_ticket']}") as ws:
        drain_until(ws, "turn_complete")
        ws.send_json({"type": "user_text", "text": "refund for order 4412"})
        drain_until(ws, "turn_complete")
        hang_up(ws)
    assert client.get("/api/conversations?q=refund", headers=h).json()["total"] == 1
    assert client.get("/api/conversations?q=zzzz", headers=h).json()["total"] == 0
    assert client.get("/api/conversations?status=completed", headers=h).json()["total"] == 1
    _, h2 = register(client, "bob@example.com")
    assert client.get("/api/conversations", headers=h2).json()["total"] == 0
    assert client.get(f"/api/conversations/{c['conversation']['id']}", headers=h2).status_code == 404
    assert client.get(f"/api/conversations/{c['conversation']['id']}/transcript", headers=h2).status_code == 404
