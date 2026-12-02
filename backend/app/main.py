import logging
import secrets
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import select, text

from . import models  # noqa: F401  (register tables)
from .config import get_settings
from .db import create_all, get_engine, session_factory
from .routers import admin, agents, auth, billing, conversations, usage
from .security import hash_password
from .services import metrics
from .services.finalize import reap_stale

log = logging.getLogger("voiceflow")


async def _bootstrap_admin() -> None:
    """Optional first admin from ADMIN_EMAIL / ADMIN_PASSWORD (set once on a fresh deployment)."""
    import os

    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if not (email and password):
        return
    async with session_factory()() as db:
        if (await db.execute(select(models.User).where(models.User.email == email.lower()))).scalar_one_or_none() is None:
            db.add(models.User(email=email.lower(), name="Admin", role="admin", plan="scale", password_hash=hash_password(password)))
            await db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    if get_settings().auto_create_tables:
        await create_all()
    await _bootstrap_admin()
    reaped = await reap_stale()  # recover conversations orphaned by a crash/redeploy
    if reaped:
        log.warning("reaped %s stale conversations", reaped)
    yield
    await get_engine().dispose()


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="VoiceFlow API", version="1.0.0", lifespan=lifespan,
                  description="Create, deploy and monitor AI voice agents.")
    app.add_middleware(CORSMiddleware, allow_origins=s.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])

    @app.middleware("http")
    async def observe(request: Request, call_next):
        started = time.perf_counter()
        response = await call_next(request)
        route = getattr(request.scope.get("route"), "path", "unmatched")
        metrics.HTTP_REQUESTS.labels(request.method, route, str(response.status_code)).inc()
        metrics.HTTP_LATENCY.labels(route).observe(time.perf_counter() - started)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cache-Control"] = "no-store"
        remaining = getattr(request.state, "rate_remaining", None)
        if remaining is not None:
            response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, exc: HTTPException):
        detail = exc.detail if isinstance(exc.detail, dict) else {"code": "error", "message": str(exc.detail)}
        return JSONResponse({"error": detail}, status_code=exc.status_code, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        fields = [{"field": ".".join(str(p) for p in e["loc"][1:]), "message": e["msg"]} for e in exc.errors()]
        return JSONResponse({"error": {"code": "validation_error", "message": "Invalid request", "fields": fields}}, status_code=422)

    @app.get("/health")
    async def health():
        async with session_factory()() as db:
            await db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get("/metrics", include_in_schema=False)
    async def prometheus(request: Request):
        token = get_settings().metrics_token
        if token and not secrets.compare_digest(request.headers.get("authorization", ""), f"Bearer {token}"):
            return Response(status_code=401)
        return Response(generate_latest(metrics.registry), media_type=CONTENT_TYPE_LATEST)

    for r in (auth.router, agents.router, conversations.router, usage.router, billing.router, admin.router):
        app.include_router(r)
    return app


app = create_app()
