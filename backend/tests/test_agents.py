from conftest import make_agent, register


def test_agent_crud(client, auth):
    _, h = auth
    a = make_agent(client, h)
    assert a["status"] == "draft" and a["voice_id"]
    assert client.patch(f"/api/agents/{a['id']}", json={"temperature": 0.9, "name": "Renamed"}, headers=h).json()["name"] == "Renamed"
    assert client.post(f"/api/agents/{a['id']}/deploy", headers=h).json()["status"] == "deployed"
    assert client.post(f"/api/agents/{a['id']}/pause", headers=h).json()["status"] == "paused"
    assert len(client.get("/api/agents", headers=h).json()) == 1
    assert client.delete(f"/api/agents/{a['id']}", headers=h).status_code == 204
    assert client.get(f"/api/agents/{a['id']}", headers=h).status_code == 404


def test_validation(client, auth):
    _, h = auth
    r = client.post("/api/agents", json={"name": "", "system_prompt": "short"}, headers=h)
    assert r.status_code == 422
    assert {f["field"] for f in r.json()["error"]["fields"]} == {"name", "system_prompt"}
    r = client.post("/api/agents", json={"name": "x", "system_prompt": "long enough prompt", "temperature": 9}, headers=h)
    assert r.status_code == 422


def test_tenant_isolation(client, auth):
    _, h1 = auth
    _, h2 = register(client, "bob@example.com")
    a = make_agent(client, h1)
    assert client.get(f"/api/agents/{a['id']}", headers=h2).status_code == 404
    assert client.patch(f"/api/agents/{a['id']}", json={"name": "hax"}, headers=h2).status_code == 404
    assert client.delete(f"/api/agents/{a['id']}", headers=h2).status_code == 404
    assert client.get("/api/agents", headers=h2).json() == []


def test_free_plan_agent_limit(client, auth):
    _, h = auth
    make_agent(client, h, name="one")
    make_agent(client, h, name="two")
    r = client.post("/api/agents", json={"name": "three", "system_prompt": "You are a third agent."}, headers=h)
    assert r.status_code == 402 and r.json()["error"]["code"] == "agent_limit"
