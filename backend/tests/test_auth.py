from conftest import register


def test_register_login_me(client):
    register(client)
    r = client.post("/api/auth/login", json={"email": "ANA@example.com", "password": "correct-horse-battery"})
    assert r.status_code == 200
    me = client.get("/api/me", headers={"Authorization": f"Bearer {r.json()['access_token']}"}).json()
    assert me["email"] == "ana@example.com" and me["role"] == "user" and me["plan"] == "free"
    assert "password_hash" not in me


def test_duplicate_email_and_weak_password(client):
    register(client)
    assert client.post("/api/auth/register", json={"email": "ana@example.com", "password": "another-long-pass"}).status_code == 409
    r = client.post("/api/auth/register", json={"email": "b@example.com", "password": "short"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "validation_error"


def test_bad_credentials_are_generic(client):
    register(client)
    wrong_pw = client.post("/api/auth/login", json={"email": "ana@example.com", "password": "nope-nope-nope"})
    unknown = client.post("/api/auth/login", json={"email": "ghost@example.com", "password": "nope-nope-nope"})
    assert wrong_pw.status_code == unknown.status_code == 401
    assert wrong_pw.json() == unknown.json()


def test_login_brute_force_lockout(client):
    register(client)
    codes = [client.post("/api/auth/login", json={"email": "ana@example.com", "password": "bad-bad-bad"}).status_code for _ in range(10)]
    assert codes[:8] == [401] * 8 and codes[8] == 429


def test_refresh_rotation_and_reuse_detection(client):
    tokens, _ = register(client)
    first = tokens["refresh_token"]
    r2 = client.post("/api/auth/refresh", json={"refresh_token": first})
    assert r2.status_code == 200
    second = r2.json()["refresh_token"]
    assert second != first
    # replaying the already-used token = theft signal: whole family is revoked
    assert client.post("/api/auth/refresh", json={"refresh_token": first}).json()["error"]["code"] == "refresh_reuse"
    assert client.post("/api/auth/refresh", json={"refresh_token": second}).status_code == 401


def test_requires_auth(client):
    assert client.get("/api/agents").status_code == 401
    assert client.get("/api/agents", headers={"Authorization": "Bearer garbage"}).status_code == 401


def test_api_key_lifecycle(client, auth):
    _, h = auth
    created = client.post("/api/api-keys", json={"name": "ci"}, headers=h).json()
    assert created["key"].startswith("vf_live_")
    listed = client.get("/api/api-keys", headers=h).json()
    assert "key" not in listed[0] and listed[0]["prefix"] == created["key"][:12]
    assert client.get("/api/me", headers={"X-API-Key": created["key"]}).status_code == 200
    client.delete(f"/api/api-keys/{created['id']}", headers=h)
    assert client.get("/api/me", headers={"X-API-Key": created["key"]}).status_code == 401


def test_rate_limit_per_plan(client, auth):
    _, h = auth  # free plan: 60 requests / minute
    codes = [client.get("/api/me", headers=h).status_code for _ in range(62)]
    assert codes.count(429) >= 1 and codes[0] == 200


def test_provider_keys_encrypted_at_rest(client, auth):
    import asyncio

    from sqlalchemy import select

    from app.db import session_factory
    from app.models import ProviderKey
    from app.security import decrypt_secret

    _, h = auth
    assert client.put("/api/provider-keys", json={"provider": "elevenlabs", "api_key": "xi-secret-key-1234"}, headers=h).status_code == 204
    listed = client.get("/api/provider-keys", headers=h).json()
    assert listed[0]["last4"] == "1234" and "xi-secret" not in str(listed)

    async def row():
        async with session_factory()() as db:
            return (await db.execute(select(ProviderKey))).scalar_one().ciphertext
    cipher = asyncio.run(row())
    assert "xi-secret" not in cipher and decrypt_secret(cipher) == "xi-secret-key-1234"
