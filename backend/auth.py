"""Hosted auth: local OSS runs as user ``local``; hosted mode verifies PocketBase tokens."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

from fastapi import Header, HTTPException, Request
from fastapi.responses import JSONResponse

from backend.config import (
    LOCAL_USER_ID,
    SHOWCASE_HANDLE,
    hosted_mode,
    storage_backend,
    test_auth_enabled,
)
from backend.storage import StorageError, ensure_profile, load_profile_by_handle, set_current_user_id, showcase_user_id

_HANDLE_RE = re.compile(r"[^a-z0-9-]+")

PUBLIC_PREFIXES = (
    "/api/me",
    "/api/public/",
    "/api/market/",
    "/docs",
    "/openapi.json",
    "/redoc",
)

READ_METHODS = {"GET", "HEAD", "OPTIONS"}


@dataclass(frozen=True)
class AuthUser:
    id: str
    email: str = ""
    signed_in: bool = False
    showcase: bool = False


def _bearer(authorization: str | None) -> str:
    if not authorization:
        return ""
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return ""
    return token.strip()


def verify_access_token(token: str) -> AuthUser:
    if not token:
        raise HTTPException(status_code=401, detail="Sign in required")
    if test_auth_enabled() and token.startswith("test:"):
        user_id = token.split(":", 1)[1].strip()
        if not user_id:
            raise HTTPException(status_code=401, detail="Invalid test token")
        return AuthUser(id=user_id, signed_in=True)
    if storage_backend() != "pocketbase":
        raise HTTPException(status_code=401, detail="Hosted auth requires PocketBase")
    try:
        from backend.pb_client import PocketBaseClient

        client = PocketBaseClient()
        try:
            payload = client.auth_refresh(token)
        finally:
            client.close()
    except Exception as exc:  # noqa: BLE001 — auth failures must surface as 401
        raise HTTPException(status_code=401, detail="Invalid or expired session") from exc
    record = payload.get("record") or {}
    user_id = str(record.get("id") or "").strip()
    if not user_id:
        raise HTTPException(status_code=401, detail="Invalid session subject")
    email = str(record.get("email") or "")
    return AuthUser(id=user_id, email=email, signed_in=True)


def local_user() -> AuthUser:
    return AuthUser(id=LOCAL_USER_ID, signed_in=True)


def showcase_user() -> AuthUser:
    return AuthUser(id=showcase_user_id(), signed_in=False, showcase=True)


def resolve_request_user(authorization: str | None) -> AuthUser:
    if not hosted_mode():
        return local_user()
    token = _bearer(authorization)
    if not token:
        return showcase_user()
    user = verify_access_token(token)
    handle = _unique_handle(user)
    ensure_profile(user.id, handle=handle, display_name=handle or "CIO")
    return user


def _unique_handle(user: AuthUser) -> str:
    raw = (user.email.split("@")[0] if user.email else "") or f"user-{user.id[:8]}"
    base = _HANDLE_RE.sub("-", raw.strip().lower()).strip("-") or f"user-{user.id[:8]}"
    if base == SHOWCASE_HANDLE:
        base = f"{base}-{user.id[:6]}"
    candidate = base
    suffix = 2
    while True:
        try:
            existing = load_profile_by_handle(candidate)
        except StorageError:
            return candidate
        if existing.user_id == user.id:
            return candidate
        candidate = f"{base}-{suffix}"
        suffix += 1


def get_optional_user(authorization: Optional[str] = Header(default=None)) -> AuthUser:
    return resolve_request_user(authorization)


def get_current_user(authorization: Optional[str] = Header(default=None)) -> AuthUser:
    user = resolve_request_user(authorization)
    if hosted_mode() and not user.signed_in:
        raise HTTPException(status_code=401, detail="Sign in required")
    return user


def bind_request_user(request: Request) -> AuthUser:
    user = resolve_request_user(request.headers.get("authorization"))
    set_current_user_id(user.id)
    request.state.user = user
    return user


async def hosted_auth_middleware(request: Request, call_next):
    path = request.url.path
    if not hosted_mode() or not path.startswith("/api/"):
        set_current_user_id(LOCAL_USER_ID if not hosted_mode() else showcase_user_id())
        return await call_next(request)

    public = path == "/api/me" or any(path.startswith(prefix) for prefix in PUBLIC_PREFIXES)
    try:
        user = resolve_request_user(request.headers.get("authorization"))
    except HTTPException as exc:
        return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

    if not user.signed_in and not public and request.method not in READ_METHODS:
        return JSONResponse(status_code=401, content={"detail": "Sign in required"})

    set_current_user_id(user.id if user.signed_in else showcase_user_id())
    request.state.user = user
    return await call_next(request)
