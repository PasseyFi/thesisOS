"""Settings, live portfolio rows, routines, and live-mode error handling."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.llm import LLMError
from backend.main import app
from backend.models import Portfolio, PortfolioLive, Routine, RoutineRun, SettingsPublic, SettingsTestResult
from backend.storage import load_portfolio, load_settings


def test_settings_roundtrip_masks_api_key(isolated_data: Path) -> None:
    client = TestClient(app)
    saved = client.put(
        "/api/settings",
        json={
            "provider": "openrouter",
            "api_key": "sk-or-test-secret-key",
            "model": "openrouter/openai/gpt-4.1-mini",
            "base_url": "",
        },
    )
    assert saved.status_code == 200
    public = SettingsPublic.model_validate(saved.json())
    assert public.api_key_set is True
    assert "sk-or-test-secret-key" not in public.api_key_masked
    assert public.mode == "live"
    assert public.model == "openrouter/openai/gpt-4.1-mini"

    fetched = client.get("/api/settings")
    assert fetched.status_code == 200
    payload = fetched.json()
    assert "sk-or-test-secret-key" not in str(payload)
    assert load_settings().api_key == "sk-or-test-secret-key"


def test_settings_test_without_key_reports_demo(isolated_data: Path) -> None:
    client = TestClient(app)
    response = client.post("/api/settings/test")
    assert response.status_code == 200
    result = SettingsTestResult.model_validate(response.json())
    assert result.ok is False
    assert result.error


def test_portfolio_live_returns_ticker_rows(isolated_data: Path) -> None:
    client = TestClient(app)
    response = client.get("/api/portfolio/live")
    assert response.status_code == 200
    book = PortfolioLive.model_validate(response.json())
    tickers = {row.ticker for row in book.rows}
    assert {"VRT", "CEG", "ETN", "FCX", "COPX"} <= tickers
    assert "TBT" not in tickers
    assert {"TLT", "IEF", "SHY"} <= tickers
    assert book.active_theses == 3
    assert book.cash_pct == 28.0
    vrt = next(row for row in book.rows if row.ticker == "VRT")
    assert vrt.live_price is not None
    assert vrt.entry_price == 118.0
    assert vrt.invalidation_price == 96.0
    assert vrt.status in {"intact", "weakening", "broken"}
    exposures = {row.tag: row for row in book.tag_exposures}
    assert exposures["electrification"].allocation_pct == 42.0
    assert exposures["electrification"].delta_pct == 42.0
    assert exposures["ai-capex"].allocation_pct == 22.0
    assert sum(row.allocation_pct for row in book.tag_exposures) > 100.0
    categories = {row.category: row for row in book.category_exposures}
    assert categories["stock"].allocation_pct == 22.0
    assert categories["metals"].allocation_pct == 20.0

    sized = client.post(
        "/api/theses/copper-structural-deficit/size",
        json={
            "positions": [
                {
                    "ticker": "FCX",
                    "direction": "long",
                    "size_pct": 14.0,
                    "role": "primary — large-cap copper producer",
                    "entry_price": 42.5,
                    "invalidation_price": 34.0,
                },
                {
                    "ticker": "COPX",
                    "direction": "short",
                    "size_pct": 8.0,
                    "role": "miners basket hedge",
                    "entry_price": 48.0,
                    "invalidation_price": 38.0,
                },
            ]
        },
    )
    assert sized.status_code == 200
    flipped = PortfolioLive.model_validate(client.get("/api/portfolio/live").json())
    copper = next(row for row in flipped.tag_exposures if row.tag == "copper")
    assert copper.allocation_pct == 22.0
    assert copper.long_pct == 14.0
    assert copper.short_pct == 8.0
    assert copper.delta_pct == 6.0


def test_book_nav_survives_sizing_and_can_be_updated(isolated_data: Path) -> None:
    client = TestClient(app)
    initial = Portfolio.model_validate(client.get("/api/portfolio").json())
    assert initial.nav == 100_000.0

    patched = client.patch("/api/portfolio", json={"nav": 250_000.0})
    assert patched.status_code == 200
    assert Portfolio.model_validate(patched.json()).nav == 250_000.0

    sized = client.post(
        "/api/theses/copper-structural-deficit/size",
        json={
            "positions": [
                {
                    "ticker": "FCX",
                    "direction": "long",
                    "size_pct": 12.0,
                    "role": "primary — large-cap copper producer",
                    "entry_price": 42.5,
                    "invalidation_price": 34.0,
                },
                {
                    "ticker": "COPX",
                    "direction": "long",
                    "size_pct": 8.0,
                    "role": "miners basket",
                    "entry_price": 48.0,
                    "invalidation_price": 38.0,
                },
            ]
        },
    )
    assert sized.status_code == 200
    stored = load_portfolio()
    assert stored.nav == 250_000.0
    assert stored.cash_pct == 28.0


def test_price_watchtower_run_now_appends_history(isolated_data: Path) -> None:
    client = TestClient(app)
    routines = client.get("/api/routines")
    assert routines.status_code == 200
    payload = [Routine.model_validate(item) for item in routines.json()]
    assert {item.id for item in payload} == {"price-watchtower", "full-thesis-interrogation"}

    ran = client.post("/api/routines/price-watchtower/run")
    assert ran.status_code == 200
    run = RoutineRun.model_validate(ran.json())
    assert run.status == "ok"
    assert "ai-power-bottleneck" in run.theses_checked
    assert run.routine_id == "price-watchtower"

    history = client.get("/api/routines/history")
    assert history.status_code == 200
    rows = [RoutineRun.model_validate(item) for item in history.json()]
    assert rows[0].id == run.id


def test_live_mode_surfaces_llm_errors(isolated_data: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    client = TestClient(app)
    saved = client.put(
        "/api/settings",
        json={
            "provider": "openrouter",
            "api_key": "sk-or-live-mode-key",
            "model": "openrouter/openai/gpt-4.1-mini",
            "base_url": "",
        },
    )
    assert saved.status_code == 200
    assert saved.json()["mode"] == "live"

    def _boom(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr("litellm.completion", _boom)

    response = client.post("/api/theses/copper-structural-deficit/red-team")
    assert response.status_code == 502
    assert "Live LLM call failed" in response.json()["detail"]
    assert "provider unavailable" in response.json()["detail"]

    with pytest.raises(LLMError):
        from backend.desks.red_team import stress_test_thesis
        from backend.storage import load_thesis

        stress_test_thesis(load_thesis("copper-structural-deficit"))


class _FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class _FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content: str) -> None:
        self.choices = [_FakeChoice(content)]


def test_live_completion_retries_transient_provider_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.llm import live_completion

    calls = {"n": 0}

    def _flaky(**_kwargs: object) -> _FakeResponse:
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("litellm.APIError: APIError: OpenrouterException - Internal Server Error")
        return _FakeResponse("OK")

    monkeypatch.setattr("litellm.completion", _flaky)
    response = live_completion(messages=[{"role": "user", "content": "OK"}])
    assert response.choices[0].message.content == "OK"
    assert calls["n"] == 3


def test_live_completion_does_not_retry_auth_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.llm import live_completion

    calls = {"n": 0}

    def _unauthorized(**_kwargs: object) -> None:
        calls["n"] += 1
        error = RuntimeError("Unauthorized")
        error.status_code = 401  # type: ignore[attr-defined]
        raise error

    monkeypatch.setattr("litellm.completion", _unauthorized)
    with pytest.raises(RuntimeError, match="Unauthorized"):
        live_completion(messages=[{"role": "user", "content": "OK"}])
    assert calls["n"] == 1
