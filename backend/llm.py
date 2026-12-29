"""Provider-agnostic structured JSON helper with Demo Mode mock fallbacks."""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from typing import Any, TypeVar

from pydantic import BaseModel, ValidationError

from backend.config import (
    LLM_MODEL,
    demo_mode,
    env_api_key_for,
    has_llm_api_key,
    hosted_mode,
    platform_openrouter_key,
)
from backend.models import AppSettings, ExecutionMeta
from backend.storage import current_user_id, ensure_profile, increment_free_runs, load_settings, settings_file_exists

T = TypeVar("T", bound=BaseModel)

MOCK_RESPONSES: dict[str, dict[str, Any]] = {
    "analyst.aggregate_claims": {
        "overview": {
            "summary": "Pending extracted theses cluster into aggregated baskets when they share a theme or complementary tickers.",
            "clusters": ["Aggregated expression"],
            "source_count": 0,
            "generated_at": "",
        },
        "claims": [],
    },
    "analyst.extract_claims": {
        "claims": [
            {
                "id": "claim-demo-1",
                "source_title": "Grid Constraints After the GPU Shortage",
                "author": "Helios Macro",
                "source_type": "letter",
                "date": "2026-12-12",
                "url": "",
                "market": "AI / Utilities",
                "title": "Interconnect queues still set the AI cluster clock",
                "core_thesis": "New GPU deliveries are sitting in crates until substations and switchgear catch up. Electrical OEMs and merchant generators with spare interconnects remain the scarce asset.",
                "contrarian_view": "If utilities accelerate large-load tariffs and behind-the-meter gas arrives in volume, the interconnect scarcity premium fades faster than equipment backlogs imply.",
                "tickers": [
                    {"ticker": "VRT", "direction": "long"},
                    {"ticker": "ETN", "direction": "long"},
                    {"ticker": "CEG", "direction": "long"},
                ],
                "timeframe": "6-12 months",
                "theme_tags": ["ai-capex", "power-generation", "data-center-infrastructure"],
                "suggested_observables": [
                    "VRT closes below invalidation for 3 sessions",
                    "Hyperscaler capex guidance remains in expansion",
                ],
                "relationship": "reinforces",
                "target_thesis_slug": "ai-power-bottleneck",
                "merge_rationale": "Same mechanism as the active AI power bottleneck thesis: cluster delivery is gated by power equipment and interconnects.",
                "proposed_diff_summary": "Append source citation and increment evidence on the existing power-bottleneck thesis.",
                "triage_status": "pending",
            }
        ]
    },
    "analyst.research_topic": {
        "title": "Draft thesis memo",
        "core_thesis": "A structured draft memo would be generated here from the research query.",
        "contrarian_view": "The draft would include the strongest bear case and crowding risk.",
        "tickers": [],
        "timeframe": "6-12 months",
    },
    "red_team.stress_test": {
        "red_team_summary": "Crowding is the primary risk. The tape already discounts a multi-year backlog, so a single guide-down can reprice the whole sleeve together.",
        "contrarian_view": "The market may already be paying for scarcity that supply response — new turbines, delayed cluster ramps, or a capex pause — can unwind within two quarters.",
        "proposed_observables": [
            {
                "id": "rt-invalidation-drawdown",
                "kind": "invalidation",
                "description": "Primary ticker closes 15% below its 60-session high.",
                "rule_type": "price_rule",
                "ticker": None,
                "operator": "pct_below_high",
                "threshold": 15.0,
                "days": 60,
                "status": "holding",
                "evidence": "",
                "last_checked": None,
            }
        ],
    },
    "risk_pm.evaluate_fit": {
        "risk_pm_notes": "Adding this sleeve would raise AI-capex factor overlap. Keep cash above 25% and trim the most crowded expression before increasing gross.",
        "recommended_size_pct_low": 8.0,
        "recommended_size_pct_high": 16.0,
        "overlap_flags": ["AI Capex"],
        "cash_pct": 32.0,
    },
    "watchtower.qualitative": {
        "status": "holding",
        "evidence": "Latest ingested sources do not contradict the qualitative observable.",
    },
    "research.build_ic_case.expression": {
        "core_thesis": "Demo IC case.",
        "key_facts": [],
        "expression_strategy": {
            "structure": "long_short_pair",
            "rationale": "Demo expression.",
            "hedge_rationale": "Demo hedge.",
        },
        "positions": [],
        "catalysts": [],
        "stance": "bull",
        "thesis_chart": {
            "title": "SPY 12M",
            "formula": "SPY",
            "rebase": True,
            "note": "Demo supporting chart.",
        },
    },
    "research.build_ic_case.risk": {
        "contrarian_view": "Demo contrarian view.",
        "observables": [],
    },
}

_PROVIDER_DEFAULT_MODELS: dict[str, str] = {
    "openrouter": "openrouter/anthropic/claude-sonnet-4",
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-sonnet-4-5",
    "gemini": "gemini/gemini-2.5-pro",
    "ollama": "ollama/llama3.1",
}


class LLMError(Exception):
    """Raised when a live LLM call fails."""


class QuotaExhausted(Exception):
    """Raised when a hosted user has used the free starter runs and has no BYO key."""

    error = "free_quota_exhausted"
    message = "You've used your 10 free AI runs. Add your own OpenRouter API key in Settings to continue."


class LLMJsonResult:
    def __init__(self, data: dict[str, Any] | BaseModel, execution: ExecutionMeta) -> None:
        self.data = data
        self.execution = execution


def mock_payload(purpose: str) -> dict[str, Any]:
    if purpose not in MOCK_RESPONSES:
        raise LLMError(f"No deterministic mock registered for purpose {purpose!r}")
    return json.loads(json.dumps(MOCK_RESPONSES[purpose]))


def _env_provider() -> str:
    if os.getenv("OPENROUTER_API_KEY", "").strip():
        return "openrouter"
    if os.getenv("OPENAI_API_KEY", "").strip():
        return "openai"
    if os.getenv("ANTHROPIC_API_KEY", "").strip():
        return "anthropic"
    if os.getenv("GEMINI_API_KEY", "").strip() or os.getenv("GOOGLE_API_KEY", "").strip():
        return "gemini"
    return "openrouter"


def _hosted_settings(stored: AppSettings) -> AppSettings | None:
    if not hosted_mode():
        return None
    if stored.api_key.strip() or stored.provider == "ollama":
        return stored
    platform_key = platform_openrouter_key()
    if platform_key:
        return stored.model_copy(
            update={
                "provider": "openrouter",
                "api_key": platform_key,
                "model": stored.model or "openrouter/anthropic/claude-sonnet-4",
            }
        )
    return stored


def consume_hosted_run() -> None:
    """Charge one hosted starter run unless the user supplied a personal key."""
    if not hosted_mode():
        return
    stored = load_settings()
    if stored.api_key.strip():
        return
    user_id = current_user_id()
    profile = ensure_profile(user_id)
    if profile.free_runs_used >= profile.free_runs_limit or not platform_openrouter_key():
        raise QuotaExhausted()
    increment_free_runs(user_id)


def effective_settings() -> AppSettings:
    stored = load_settings()
    hosted = _hosted_settings(stored)
    if hosted is not None:
        return hosted
    if settings_file_exists():
        if stored.api_key.strip() or stored.provider == "ollama":
            return stored
        env_key = env_api_key_for(stored.provider) or (
            env_api_key_for(_env_provider()) if has_llm_api_key() else ""
        )
        if env_key and not demo_mode():
            return stored.model_copy(update={"api_key": env_key})
        return stored

    provider = _env_provider()
    model = LLM_MODEL
    if provider == "openrouter" and not model.startswith("openrouter/"):
        model = _PROVIDER_DEFAULT_MODELS["openrouter"]
    return AppSettings(
        provider=provider,  # type: ignore[arg-type]
        api_key="" if demo_mode() else env_api_key_for(provider),
        model=model or _PROVIDER_DEFAULT_MODELS[provider],
        base_url=os.getenv("OLLAMA_BASE_URL", "").strip(),
    )


def has_live_credentials(settings: AppSettings | None = None) -> bool:
    current = settings or effective_settings()
    if current.provider == "ollama":
        return True
    return bool(current.api_key.strip())


def is_demo_mode() -> bool:
    settings = effective_settings()
    if hosted_mode() and has_live_credentials(settings):
        return False
    if settings_file_exists() and has_live_credentials(settings):
        return False
    if has_live_credentials(settings) and not demo_mode():
        return False
    return True


def mask_api_key(key: str) -> str:
    cleaned = key.strip()
    if not cleaned:
        return ""
    if len(cleaned) <= 8:
        return "••••••••"
    return f"{cleaned[:4]}…{cleaned[-4:]}"


def current_execution(latency_ms: int = 0) -> ExecutionMeta:
    settings = effective_settings()
    if is_demo_mode():
        return ExecutionMeta(model="demo", latency_ms=latency_ms, mode="demo")
    return ExecutionMeta(model=settings.model, latency_ms=latency_ms, mode="live")


def merge_execution(parts: list[ExecutionMeta], fallback_latency_ms: int = 0) -> ExecutionMeta:
    if not parts:
        return current_execution(fallback_latency_ms)
    return ExecutionMeta(
        model=parts[-1].model,
        latency_ms=sum(item.latency_ms for item in parts),
        mode=parts[-1].mode,
    )


def _litellm_model(settings: AppSettings) -> str:
    model = settings.model.strip() or _PROVIDER_DEFAULT_MODELS[settings.provider]
    if settings.provider == "openrouter" and not model.startswith("openrouter/"):
        return f"openrouter/{model}"
    if settings.provider == "gemini" and not model.startswith("gemini/"):
        return f"gemini/{model}"
    if settings.provider == "ollama" and not model.startswith("ollama/") and "/" not in model:
        return f"ollama/{model}"
    return model


def _completion_kwargs(settings: AppSettings) -> dict[str, Any]:
    kwargs: dict[str, Any] = {"model": _litellm_model(settings)}
    if settings.api_key.strip():
        kwargs["api_key"] = settings.api_key.strip()
    if settings.provider == "ollama":
        kwargs["api_base"] = settings.base_url.strip() or "http://127.0.0.1:11434"
    elif settings.base_url.strip():
        kwargs["api_base"] = settings.base_url.strip()
    return kwargs


def _parse_json_content(content: str) -> dict[str, Any]:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    payload = json.loads(text)
    if isinstance(payload, list):
        return {"claims": payload}
    if not isinstance(payload, dict):
        raise LLMError("LLM JSON root must be an object")
    return payload


def _short_error(exc: Exception, limit: int = 480) -> str:
    text = str(exc).replace("\n", " ")
    if len(text) <= limit:
        return text
    return f"{text[:limit]}… ({len(text)} chars)"


_RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
_RETRYABLE_MARKERS = (
    "internal server error",
    "provider unavailable",
    "bad gateway",
    "service unavailable",
    "gateway timeout",
    "timeout",
    "timed out",
    "overloaded",
    "rate limit",
    "temporarily unavailable",
    "connection reset",
    "connection aborted",
    "empty content",
)


def is_transient_llm_error(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None)
    if isinstance(status, int) and status in _RETRYABLE_STATUS:
        return True
    text = str(exc).lower()
    return any(marker in text for marker in _RETRYABLE_MARKERS)


def _retry_delay_seconds(attempt: int) -> float:
    if os.getenv("PYTEST_CURRENT_TEST"):
        return 0.0
    return 1.25 * (attempt + 1)


def live_completion(**kwargs: Any) -> Any:
    """Call the live provider, retrying transient OpenRouter/provider failures."""
    from litellm import completion

    last_error: Exception | None = None
    attempts = 3
    for attempt in range(attempts):
        try:
            response = completion(**kwargs)
            content = getattr(response.choices[0].message, "content", None)
            if not content:
                raise LLMError("LLM returned empty content")
            return response
        except LLMError as exc:
            last_error = exc
            if attempt == attempts - 1:
                raise
            time.sleep(_retry_delay_seconds(attempt))
        except Exception as exc:  # noqa: BLE001 — classify provider failures before retrying
            last_error = exc
            if attempt == attempts - 1 or not is_transient_llm_error(exc):
                raise
            time.sleep(_retry_delay_seconds(attempt))
    raise last_error or LLMError("Live LLM call failed")


def complete_json(
    *,
    purpose: str,
    system_prompt: str,
    user_prompt: str,
    response_model: type[T] | None = None,
    mock_override: dict[str, Any] | None = None,
    coerce: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
) -> LLMJsonResult:
    """Return structured JSON from the configured LLM, or a mock in Demo Mode.

    Live Mode never falls back to mock data. JSON parse failures retry once.
    """

    def _fallback() -> dict[str, Any]:
        if mock_override is not None:
            return json.loads(json.dumps(mock_override))
        return mock_payload(purpose)

    started = time.perf_counter()
    if is_demo_mode():
        payload = _fallback()
        if coerce is not None:
            payload = coerce(payload)
        data: dict[str, Any] | T = payload
        if response_model is not None:
            data = response_model.model_validate(payload)
        latency_ms = int((time.perf_counter() - started) * 1000)
        return LLMJsonResult(data, current_execution(latency_ms))

    settings = effective_settings()
    last_error: Exception | None = None
    prompt = user_prompt
    for _attempt in range(2):
        try:
            response = live_completion(
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": prompt},
                ],
                response_format={"type": "json_object"},
                **_completion_kwargs(settings),
            )
            content = response.choices[0].message.content
            payload = _parse_json_content(content)
            if coerce is not None:
                payload = coerce(payload)
            data = payload
            if response_model is not None:
                data = response_model.model_validate(payload)
            latency_ms = int((time.perf_counter() - started) * 1000)
            return LLMJsonResult(data, current_execution(latency_ms))
        except (json.JSONDecodeError, ValidationError, LLMError) as exc:
            last_error = exc
            prompt = (
                f"{user_prompt}\n\nThe previous JSON failed validation:\n{exc}\n"
                "Return corrected JSON only. Nested fields such as key_facts, catalysts, "
                "positions, and observables must be objects, not plain strings."
            )
            continue
        except Exception as exc:  # noqa: BLE001 — live failures must surface to the UI
            latency_ms = int((time.perf_counter() - started) * 1000)
            raise LLMError(f"Live LLM call failed ({settings.model}, {latency_ms} ms): {_short_error(exc)}") from exc

    latency_ms = int((time.perf_counter() - started) * 1000)
    raise LLMError(
        f"Live LLM JSON parse failed after retry ({settings.model}, {latency_ms} ms): {_short_error(last_error or LLMError('unknown parse error'))}"
    )


def test_live_connection() -> tuple[bool, int, str, str | None]:
    settings = effective_settings()
    model = _litellm_model(settings)
    if is_demo_mode():
        return False, 0, model, "No API key configured. Save a provider key in Settings to leave Demo Mode."

    started = time.perf_counter()
    try:
        response = live_completion(
            messages=[{"role": "user", "content": "Reply with the single word OK."}],
            max_tokens=256,
            **_completion_kwargs(settings),
        )
        content = response.choices[0].message.content
        latency_ms = int((time.perf_counter() - started) * 1000)
        if not content:
            return False, latency_ms, model, "Provider returned empty content"
        return True, latency_ms, model, None
    except Exception as exc:  # noqa: BLE001 — test endpoint must report the provider error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return False, latency_ms, model, str(exc)
