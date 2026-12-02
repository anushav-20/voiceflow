"""Background jobs. All are idempotent so at-least-once delivery + retries are safe."""
import asyncio

from app.config import get_settings
from app.db import create_all, get_engine, init_engine, session_factory
from app.services import billing
from app.services.finalize import finalize_conversation, reap_stale

from .celery_app import celery

RETRY = dict(autoretry_for=(Exception,), retry_backoff=2, retry_backoff_max=120, retry_jitter=True, max_retries=6)


def _run(coro_fn):
    """Run one async job on a fresh event loop *and* a fresh engine (pooled connections are bound to the
    loop that created them, so an engine must never outlive its asyncio.run)."""
    async def wrapper():
        init_engine()
        try:
            if get_settings().auto_create_tables:
                await create_all()
            return await coro_fn()
        finally:
            await get_engine().dispose()
    return asyncio.run(wrapper())


@celery.task(name="voiceflow.finalize_conversation", **RETRY)
def finalize_conversation_task(conversation_id: str) -> dict:
    return _run(lambda: finalize_conversation(conversation_id))


@celery.task(name="voiceflow.reap_stale", **RETRY)
def reap_stale_task() -> int:
    return _run(reap_stale)


@celery.task(name="voiceflow.report_usage", **RETRY)
def report_usage_task() -> dict:
    async def go():
        async with session_factory()() as db:
            return await billing.report_usage(db)
    return _run(go)
