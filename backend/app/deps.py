"""FastAPI dependencies: authentication (JWT or API key), RBAC and rate limiting."""
from datetime import datetime, timezone

import jwt
from fastapi import Depends, Header, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .db import get_db
from .models import ApiKey, User
from .security import decode_access_token, sha256
from .services.plans import get_plan
from .services.usage import check_rate_limit


class ApiError(HTTPException):
    def __init__(self, status: int, code: str, message: str, headers: dict | None = None):
        super().__init__(status_code=status, detail={"code": code, "message": message}, headers=headers)


async def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    x_api_key: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> User:
    user: User | None = None
    subject = ""
    if x_api_key:
        row = (await db.execute(select(ApiKey).where(ApiKey.key_hash == sha256(x_api_key), ApiKey.revoked.is_(False)))).scalar_one_or_none()
        if row:
            row.last_used_at = datetime.now(timezone.utc)
            user = await db.get(User, row.user_id)
            subject = f"key:{row.id}"
            await db.commit()
    elif authorization and authorization.lower().startswith("bearer "):
        try:
            payload = decode_access_token(authorization[7:])
        except jwt.PyJWTError:
            raise ApiError(401, "invalid_token", "Invalid or expired token") from None
        user = await db.get(User, payload["sub"])
        subject = f"user:{payload['sub']}"
    if user is None or not user.is_active:
        raise ApiError(401, "unauthorized", "Authentication required")

    allowed, remaining = await check_rate_limit(subject, get_plan(user.plan))
    request.state.rate_remaining = remaining
    if not allowed:
        raise ApiError(429, "rate_limited", "Too many requests", headers={"Retry-After": "60"})
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role != "admin":
        raise ApiError(403, "forbidden", "Admin access required")
    return user
