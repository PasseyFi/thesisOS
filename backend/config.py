"""Environment configuration for ThesisOS."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR: Path = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

_API_KEY_ENV_VARS: tuple[str, ...] = (
    "OPENROUTER_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GROQ_API_KEY",
    "LITELLM_API_KEY",
)


def _env_flag(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def data_dir() -> Path:
    override = os.getenv("THESISOS_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return (ROOT_DIR / "data").resolve()


LLM_MODEL: str = os.getenv("LLM_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini"


def demo_mode() -> bool:
    return _env_flag("DEMO_MODE", default=False)


DEMO_MODE: bool = demo_mode()


def has_llm_api_key() -> bool:
    return any(os.getenv(name, "").strip() for name in _API_KEY_ENV_VARS)


def env_api_key_for(provider: str) -> str:
    mapping = {
        "openrouter": ("OPENROUTER_API_KEY", "LITELLM_API_KEY"),
        "openai": ("OPENAI_API_KEY", "LITELLM_API_KEY"),
        "anthropic": ("ANTHROPIC_API_KEY", "LITELLM_API_KEY"),
        "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY", "LITELLM_API_KEY"),
        "ollama": ("LITELLM_API_KEY",),
    }
    for name in mapping.get(provider, ()):
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def scheduler_disabled() -> bool:
    return _env_flag("THESISOS_DISABLE_SCHEDULER", default=False)


def storage_backend() -> str:
    raw = os.getenv("STORAGE_BACKEND", "file").strip().lower() or "file"
    if raw not in {"file", "pocketbase", "memory"}:
        return "file"
    return raw


def hosted_mode() -> bool:
    return _env_flag("HOSTED_MODE", default=False)


def cors_origins() -> list[str]:
    raw = os.getenv("CORS_ORIGINS", "").strip()
    if not raw:
        return ["http://localhost:5173", "http://127.0.0.1:5173"]
    return [item.strip() for item in raw.split(",") if item.strip()]


def pocketbase_url() -> str:
    return os.getenv("POCKETBASE_URL", "http://pocketbase:8090").strip() or "http://pocketbase:8090"


def pocketbase_admin_email() -> str:
    return (
        os.getenv("POCKETBASE_ADMIN_EMAIL", "").strip()
        or os.getenv("PB_ADMIN_EMAIL", "").strip()
    )


def pocketbase_admin_password() -> str:
    return (
        os.getenv("POCKETBASE_ADMIN_PASSWORD", "").strip()
        or os.getenv("PB_ADMIN_PASSWORD", "").strip()
    )


def platform_openrouter_key() -> str:
    return os.getenv("PLATFORM_OPENROUTER_API_KEY", "").strip()


def test_auth_enabled() -> bool:
    return _env_flag("THESISOS_TEST_AUTH", default=False)


SHOWCASE_USER_ID = "00000000-0000-4000-8000-000000000001"
SHOWCASE_HANDLE = "showcase"
LOCAL_USER_ID = "local"


def use_mock_llm() -> bool:
    """Demo Mode when no live credentials are configured."""
    from backend.llm import is_demo_mode

    return is_demo_mode()
