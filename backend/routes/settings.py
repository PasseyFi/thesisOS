"""BYO LLM settings: persist, mask, and test provider credentials."""

from __future__ import annotations

from fastapi import APIRouter

from backend.llm import (
    effective_settings,
    has_live_credentials,
    is_demo_mode,
    mask_api_key,
    test_live_connection,
)
from backend.models import AppSettings, SettingsPublic, SettingsTestResult, SettingsUpdate
from backend.storage import load_settings, save_settings, settings_file_exists
from backend.tools.registry import reset_registry

router = APIRouter(prefix="/api/settings", tags=["settings"])

_MASK_MARKERS = ("…", "•", "*")


def _looks_masked(value: str) -> bool:
    return any(marker in value for marker in _MASK_MARKERS)


def public_settings() -> SettingsPublic:
    settings = effective_settings()
    stored = load_settings() if settings_file_exists() else settings
    stored_key = stored.api_key if settings_file_exists() else settings.api_key
    key_for_mask = stored_key or settings.api_key
    search_key = stored.search_api_key
    mode = "demo" if is_demo_mode() else "live"
    label = "Demo Mode — Add API Key" if mode == "demo" else f"Live: {settings.model}"
    return SettingsPublic(
        provider=settings.provider,
        api_key_masked=mask_api_key(key_for_mask),
        api_key_set=bool(key_for_mask.strip()) or (settings.provider == "ollama" and has_live_credentials(settings)),
        model=settings.model,
        base_url=settings.base_url,
        mode=mode,
        live_label=label,
        search_provider=stored.search_provider,
        search_api_key_masked=mask_api_key(search_key),
        search_api_key_set=bool(search_key.strip()),
        mcp_servers=stored.mcp_servers,
    )


@router.get("", response_model=SettingsPublic)
def get_settings() -> SettingsPublic:
    return public_settings()


@router.put("", response_model=SettingsPublic)
def put_settings(payload: SettingsUpdate) -> SettingsPublic:
    current = load_settings() if settings_file_exists() else effective_settings()
    incoming_key = payload.api_key
    if incoming_key is None or _looks_masked(incoming_key) or incoming_key.strip() == current.api_key:
        api_key = current.api_key
    else:
        api_key = incoming_key.strip()

    incoming_search = payload.search_api_key
    if incoming_search is None or _looks_masked(incoming_search) or incoming_search.strip() == current.search_api_key:
        search_api_key = current.search_api_key
    else:
        search_api_key = incoming_search.strip()

    saved = AppSettings(
        provider=payload.provider,
        api_key=api_key,
        model=payload.model.strip() or current.model,
        base_url=payload.base_url.strip(),
        search_provider=payload.search_provider or current.search_provider,
        search_api_key=search_api_key,
        mcp_servers=payload.mcp_servers if payload.mcp_servers is not None else current.mcp_servers,
    )
    save_settings(saved)
    reset_registry()
    return public_settings()


@router.post("/test", response_model=SettingsTestResult)
def post_settings_test() -> SettingsTestResult:
    ok, latency_ms, model, error = test_live_connection()
    return SettingsTestResult(ok=ok, latency_ms=latency_ms, model=model, error=error)
