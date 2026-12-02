import asyncio
import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="vf-tests-")
os.environ.update({
    "ENV": "test", "CELERY_EAGER": "true", "LOCAL_STORAGE_DIR": os.path.join(_TMP, "storage"),
    "JWT_SECRET": "test-secret-test-secret-test-secret-12345", "STRIPE_WEBHOOK_SECRET": "whsec_test",
    "ELEVENLABS_API_KEY": "", "OPENAI_API_KEY": "", "STRIPE_SECRET_KEY": "", "S3_BUCKET": "",
})

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db import init_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services import kv, metrics, resilience  # noqa: E402


def run(coro):
    return asyncio.run(coro)


@pytest.fixture
def client(tmp_path):
    init_engine(f"sqlite+aiosqlite:///{tmp_path / 'test.db'}")
    kv.reset_kv()
    resilience.reset_breakers()
    metrics.recent_errors.clear()
    with TestClient(create_app()) as c:
        yield c


def register(client, email="ana@example.com", password="correct-horse-battery", name="Ana"):
    r = client.post("/api/auth/register", json={"email": email, "password": password, "name": name})
    assert r.status_code == 201, r.text
    tokens = r.json()
    return tokens, {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
def auth(client):
    return register(client)


def make_agent(client, headers, **over):
    body = {"name": "Support Bot", "system_prompt": "You are a friendly support agent for Acme.", **over}
    r = client.post("/api/agents", json=body, headers=headers)
    assert r.status_code == 201, r.text
    return r.json()


def make_admin(email):
    from sqlalchemy import select

    from app.db import session_factory
    from app.models import User

    async def go():
        async with session_factory()() as db:
            u = (await db.execute(select(User).where(User.email == email))).scalar_one()
            u.role = "admin"
            await db.commit()
    run(go())
