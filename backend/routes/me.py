"""Current session, quota, and profile sharing."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request

from backend.auth import AuthUser, get_optional_user
from backend.config import LOCAL_USER_ID, SHOWCASE_HANDLE, hosted_mode
from backend.models import MeResponse, Profile, ProfileUpdate
from backend.storage import StorageError, ensure_profile, load_profile, load_profile_by_handle, save_profile

_HANDLE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")

router = APIRouter(prefix="/api", tags=["me"])


def _request_user(request: Request) -> AuthUser:
    user = getattr(request.state, "user", None)
    if isinstance(user, AuthUser):
        return user
    return get_optional_user(request.headers.get("authorization"))


@router.get("/me", response_model=MeResponse)
def get_me(request: Request) -> MeResponse:
    if not hosted_mode():
        profile = ensure_profile(LOCAL_USER_ID)
        return MeResponse(hosted_mode=False, user=profile, free_runs_used=0, free_runs_limit=10)
    user = _request_user(request)
    if not user.signed_in:
        return MeResponse(hosted_mode=True, user=None, free_runs_used=0, free_runs_limit=10)
    profile = ensure_profile(user.id)
    return MeResponse(
        hosted_mode=True,
        user=profile,
        email=user.email,
        free_runs_used=profile.free_runs_used,
        free_runs_limit=profile.free_runs_limit,
    )


@router.patch("/me", response_model=Profile)
def patch_me(payload: ProfileUpdate, request: Request) -> Profile:
    if not hosted_mode():
        raise HTTPException(status_code=400, detail="Profile sharing is a hosted-mode feature")
    user = _request_user(request)
    if not user.signed_in:
        raise HTTPException(status_code=401, detail="Sign in required")
    profile = load_profile(user.id)
    updates: dict[str, object] = {}
    if payload.handle is not None:
        handle = payload.handle.strip().lower()
        if not handle:
            raise HTTPException(status_code=400, detail="Handle cannot be empty")
        if handle == SHOWCASE_HANDLE:
            raise HTTPException(status_code=400, detail="Handle showcase is reserved")
        if not _HANDLE_RE.match(handle):
            raise HTTPException(status_code=400, detail="Handle must be lowercase letters, numbers, and hyphens")
        try:
            existing = load_profile_by_handle(handle)
        except StorageError:
            existing = None
        if existing is not None and existing.user_id != user.id:
            raise HTTPException(status_code=409, detail="Handle already taken")
        updates["handle"] = handle
        updates["display_name"] = handle
    if payload.display_name is not None:
        updates["display_name"] = payload.display_name.strip()
    if payload.portfolio_public is not None:
        updates["portfolio_public"] = payload.portfolio_public
    return save_profile(profile.model_copy(update=updates))
