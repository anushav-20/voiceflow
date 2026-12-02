from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..db import get_db
from ..deps import ApiError, get_current_user
from ..models import ApiKey, ProviderKey, RefreshToken, User, uid, utcnow
from ..schemas import (ApiKeyCreate, ApiKeyCreated, ApiKeyOut, LoginIn, ProviderKeyIn, RefreshIn,
                       RegisterIn, TokenOut, UserOut)
from ..security import (create_access_token, encrypt_secret, hash_password, new_api_key, new_refresh_token,
                        sha256, verify_password)
from ..services.kv import get_kv

router = APIRouter(prefix="/api", tags=["auth"])
_DUMMY_HASH = hash_password("not-a-real-password")  # constant-time-ish login for unknown emails


async def _issue(db: AsyncSession, user: User, family: str | None = None) -> TokenOut:
    raw = new_refresh_token()
    db.add(RefreshToken(user_id=user.id, token_hash=sha256(raw), family=family or uid(),
                        expires_at=utcnow() + timedelta(days=get_settings().refresh_token_days)))
    await db.commit()
    return TokenOut(access_token=create_access_token(user.id, user.role), refresh_token=raw)


@router.post("/auth/register", response_model=TokenOut, status_code=201)
async def register(body: RegisterIn, db: AsyncSession = Depends(get_db)):
    email = body.email.lower()
    if (await db.execute(select(User).where(User.email == email))).scalar_one_or_none():
        raise ApiError(409, "email_taken", "An account with this email already exists")
    user = User(email=email, name=body.name, password_hash=hash_password(body.password))
    db.add(user)
    await db.flush()
    return await _issue(db, user)


@router.post("/auth/login", response_model=TokenOut)
async def login(body: LoginIn, db: AsyncSession = Depends(get_db)):
    email = body.email.lower()
    # brute-force protection: 8 attempts / 5 min per email
    kv = get_kv()
    key = f"login:{email}"
    attempts = await kv.incr(key)
    if attempts == 1:
        await kv.expire(key, 300)
    if attempts > 8:
        raise ApiError(429, "too_many_attempts", "Too many login attempts. Try again in a few minutes.")
    user = (await db.execute(select(User).where(User.email == email))).scalar_one_or_none()
    ok = verify_password(body.password, user.password_hash if user else _DUMMY_HASH)
    if not user or not ok or not user.is_active:
        raise ApiError(401, "invalid_credentials", "Invalid email or password")
    await kv.delete(key)
    return await _issue(db, user)


@router.post("/auth/refresh", response_model=TokenOut)
async def refresh(body: RefreshIn, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == sha256(body.refresh_token)))).scalar_one_or_none()
    if row is None:
        raise ApiError(401, "invalid_refresh", "Invalid refresh token")
    expires = row.expires_at if row.expires_at.tzinfo else row.expires_at.replace(tzinfo=utcnow().tzinfo)
    if row.used or row.revoked:
        # Reuse of a rotated token => likely theft: revoke the whole family.
        await db.execute(update(RefreshToken).where(RefreshToken.family == row.family).values(revoked=True))
        await db.commit()
        raise ApiError(401, "refresh_reuse", "Refresh token reuse detected; please sign in again")
    if expires < utcnow():
        raise ApiError(401, "invalid_refresh", "Refresh token expired")
    user = await db.get(User, row.user_id)
    if not user or not user.is_active:
        raise ApiError(401, "unauthorized", "Account disabled")
    row.used = True
    return await _issue(db, user, family=row.family)


@router.post("/auth/logout", status_code=204)
async def logout(body: RefreshIn, db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(RefreshToken).where(RefreshToken.token_hash == sha256(body.refresh_token)))).scalar_one_or_none()
    if row:
        await db.execute(update(RefreshToken).where(RefreshToken.family == row.family).values(revoked=True))
        await db.commit()


@router.get("/me", response_model=UserOut)
async def me(user: User = Depends(get_current_user)):
    return user


# ------------------------------------------------------------------ API keys
@router.get("/api-keys", response_model=list[ApiKeyOut])
async def list_keys(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    return (await db.execute(select(ApiKey).where(ApiKey.user_id == user.id).order_by(ApiKey.created_at.desc()))).scalars().all()


@router.post("/api-keys", response_model=ApiKeyCreated, status_code=201)
async def create_key(body: ApiKeyCreate, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    raw, prefix, digest = new_api_key()
    row = ApiKey(user_id=user.id, name=body.name, prefix=prefix, key_hash=digest)
    db.add(row)
    await db.commit()
    return ApiKeyCreated(**ApiKeyOut.model_validate(row).model_dump(), key=raw)


@router.delete("/api-keys/{key_id}", status_code=204)
async def revoke_key(key_id: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = await db.get(ApiKey, key_id)
    if not row or row.user_id != user.id:
        raise ApiError(404, "not_found", "API key not found")
    row.revoked = True
    await db.commit()


# ------------------------------------------------------------------ bring-your-own provider keys
@router.get("/provider-keys")
async def list_provider_keys(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (await db.execute(select(ProviderKey).where(ProviderKey.user_id == user.id))).scalars().all()
    return [{"provider": r.provider, "last4": r.last4, "created_at": r.created_at} for r in rows]  # never the secret


@router.put("/provider-keys", status_code=204)
async def put_provider_key(body: ProviderKeyIn, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(ProviderKey).where(ProviderKey.user_id == user.id, ProviderKey.provider == body.provider))).scalar_one_or_none()
    cipher = encrypt_secret(body.api_key)
    if row:
        row.ciphertext, row.last4 = cipher, body.api_key[-4:]
    else:
        db.add(ProviderKey(user_id=user.id, provider=body.provider, ciphertext=cipher, last4=body.api_key[-4:]))
    await db.commit()


@router.delete("/provider-keys/{provider}", status_code=204)
async def delete_provider_key(provider: str, user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    row = (await db.execute(select(ProviderKey).where(ProviderKey.user_id == user.id, ProviderKey.provider == provider))).scalar_one_or_none()
    if row:
        await db.delete(row)
        await db.commit()
