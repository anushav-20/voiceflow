"""The Celery tasks run on their own event loop + engine; make sure that works and stays idempotent."""
import asyncio

from app.config import get_settings
from app.db import create_all, init_engine, session_factory
from app.models import Agent, Conversation, User


def test_celery_tasks_run_on_fresh_loops_and_are_idempotent(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "database_url", f"sqlite+aiosqlite:///{tmp_path / 'w.db'}")

    async def seed():
        init_engine()
        await create_all()
        async with session_factory()() as db:
            u = User(email="w@example.com", password_hash="x")
            db.add(u)
            await db.flush()
            a = Agent(user_id=u.id, name="n", system_prompt="You are a test agent.")
            db.add(a)
            await db.flush()
            c = Conversation(user_id=u.id, agent_id=a.id)
            db.add(c)
            await db.commit()
            return c.id

    cid = asyncio.run(seed())
    from worker.tasks import finalize_conversation_task, report_usage_task, reap_stale_task

    first = finalize_conversation_task.apply(args=[cid]).get()
    second = finalize_conversation_task.apply(args=[cid]).get()  # redelivery: same result, no error
    assert first == second == {"ok": True, "status": "completed", "turns": 0}
    assert reap_stale_task.apply().get() == 0
    assert report_usage_task.apply().get() == {"users": 0, "rows_reported": 0}
