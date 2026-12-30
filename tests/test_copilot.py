"""Copilot financials, tool-loop cap, and human-approved proposals."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from backend.desks.copilot import MAX_TOOL_ITERATIONS, run_copilot_chat
from backend.main import app
from backend.models import (
    CopilotChatRequest,
    CopilotChatResponse,
    CopilotCreateThesisDraft,
    CopilotProposal,
    CopilotUpdateThesisDraft,
    Observable,
    Position,
    Thesis,
    ThesisChartSpec,
)
from backend.storage import load_changelog, load_thesis, save_thesis
from backend.tools.market_data import get_financials
from backend.tools.registry import ToolRegistry


class _FakeTicker:
    def __init__(self, info: dict[str, object] | None = None) -> None:
        self.info = info or {}
        self.balance_sheet = pd.DataFrame()
        self.quarterly_balance_sheet = pd.DataFrame()
        self.financials = pd.DataFrame()
        self.income_stmt = pd.DataFrame()
        self.quarterly_financials = pd.DataFrame()
        self.quarterly_income_stmt = pd.DataFrame()
        self.cashflow = pd.DataFrame()
        self.quarterly_cashflow = pd.DataFrame()


def test_get_financials_missing_fields_stay_none(monkeypatch) -> None:
    class FakeYF:
        @staticmethod
        def Ticker(_symbol: str) -> _FakeTicker:
            handle = _FakeTicker()
            handle.balance_sheet = pd.DataFrame(
                {"2025-12-31": [200.0]},
                index=["Total Debt"],
            )
            return handle

    monkeypatch.setattr("yfinance.Ticker", FakeYF.Ticker)
    result = get_financials("CRWV")
    assert result.ticker == "CRWV"
    assert result.market_cap is None
    assert result.total_debt == 200.0
    assert result.total_cash is None
    assert result.net_debt == 200.0
    assert result.ebitda is None
    assert result.net_debt_to_ebitda is None
    assert result.revenue_growth_pct is None
    assert result.operating_margin_pct is None
    assert result.free_cash_flow is None
    assert result.error is None


def test_get_financials_offline_error_is_graceful(monkeypatch) -> None:
    class BoomYF:
        @staticmethod
        def Ticker(_symbol: str) -> _FakeTicker:
            raise RuntimeError("offline")

    monkeypatch.setattr("yfinance.Ticker", BoomYF.Ticker)
    result = get_financials("NBIS")
    assert result.ticker == "NBIS"
    assert result.market_cap is None
    assert result.net_debt_to_ebitda is None
    assert result.error is not None
    assert "offline" in result.error


def test_copilot_tool_loop_cap(isolated_data: Path, monkeypatch) -> None:
    monkeypatch.setattr("backend.desks.copilot.is_demo_mode", lambda: False)
    calls = {"n": 0}

    def fake_complete(_messages: list[dict[str, str]]) -> dict[str, object]:
        calls["n"] += 1
        return {"tool_calls": [{"tool": "get_ticker_snapshot", "args": {"ticker": "SPY"}}]}

    monkeypatch.setattr("backend.desks.copilot._live_complete", fake_complete)

    registry = ToolRegistry()

    def fake_call(name: str, args: dict[str, object] | None = None) -> object:
        payload = args or {}
        return {"ticker": str(payload.get("ticker") or "SPY"), "price": 100.0, "return_6m_pct": 1.2}

    monkeypatch.setattr(registry, "call_tool", fake_call)
    response = run_copilot_chat(
        CopilotChatRequest(message="Keep fetching SPY", history=[], context_type="global"),
        registry=registry,
    )
    assert response.mode == "live"
    assert len(response.tool_trace) == MAX_TOOL_ITERATIONS
    assert all(item.tool == "get_ticker_snapshot" for item in response.tool_trace)
    assert "cap" in response.reply.lower()
    assert calls["n"] >= MAX_TOOL_ITERATIONS + 1


def _fake_registry(monkeypatch) -> ToolRegistry:
    registry = ToolRegistry()

    def fake_call(name: str, args: dict[str, object] | None = None) -> object:
        payload = args or {}
        ticker = str(payload.get("ticker") or "CRWV")
        if name == "web_search":
            return [{"title": "Neocloud peers CRWV NBIS IREN CIFR", "url": "https://example.com", "snippet": "GPU cloud"}]
        if name == "get_financials":
            leverage = {"CRWV": 6.4, "NBIS": 1.8, "IREN": 3.1, "CIFR": 4.2}.get(ticker, 2.0)
            return {
                "ticker": ticker,
                "market_cap": 10_000_000_000,
                "total_debt": 1_000_000_000,
                "total_cash": 400_000_000,
                "net_debt": 600_000_000,
                "ebitda": 200_000_000,
                "debt_to_equity": 80.0,
                "net_debt_to_ebitda": leverage,
                "revenue_growth_pct": 40.0,
                "operating_margin_pct": 12.0,
                "free_cash_flow": -50_000_000,
            }
        if name == "get_ticker_snapshot":
            return {"ticker": ticker, "price": 40.0, "return_6m_pct": 8.0}
        if name == "get_pair_stats":
            return {
                "ticker": ticker,
                "benchmark": str(payload.get("benchmark") or "SPY"),
                "correlation_6m": 0.72,
                "beta_6m": 1.1,
                "rel_return_6m_pct": 3.4,
            }
        if name == "evaluate_driver_formula":
            return {"formula": str(payload.get("formula") or ""), "kind": "ratio", "last": 1.2, "return_6m_pct": 4.0}
        return {}

    monkeypatch.setattr(registry, "call_tool", fake_call)
    monkeypatch.setattr("backend.desks.copilot.get_registry", lambda: registry)
    return registry


class _FakeMessage:
    def __init__(self, content: str) -> None:
        self.content = content


class _FakeChoice:
    def __init__(self, content: str) -> None:
        self.message = _FakeMessage(content)


class _FakeResponse:
    def __init__(self, content: str) -> None:
        self.choices = [_FakeChoice(content)]


def test_copilot_chat_retries_transient_openrouter_error(isolated_data: Path, monkeypatch) -> None:
    client = TestClient(app)
    saved = client.put(
        "/api/settings",
        json={
            "provider": "openrouter",
            "api_key": "sk-or-live-mode-key",
            "model": "google/gemini-4-neon",
            "base_url": "",
        },
    )
    assert saved.status_code == 200
    calls = {"n": 0}

    def _flaky(**_kwargs: object) -> _FakeResponse:
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("litellm.APIError: APIError: OpenrouterException - Internal Server Error")
        return _FakeResponse('{"reply":"Cash is the largest residual sleeve.","proposals":[]}')

    monkeypatch.setattr("litellm.completion", _flaky)
    response = client.post(
        "/api/copilot/chat",
        json={
            "message": "Where is my biggest hidden concentration risk?",
            "history": [],
            "context_type": "portfolio",
        },
    )
    assert response.status_code == 200
    payload = CopilotChatResponse.model_validate(response.json())
    assert payload.mode == "live"
    assert "Cash is the largest residual sleeve." in payload.reply
    assert calls["n"] == 2


def test_demo_copilot_screen_returns_trace_table_and_proposal(isolated_data: Path, monkeypatch) -> None:
    _fake_registry(monkeypatch)
    client = TestClient(app)
    response = client.post(
        "/api/copilot/chat",
        json={
            "message": "Screen neoclouds by debt and build a long/short credit-spread thesis",
            "history": [],
            "context_type": "global",
        },
    )
    assert response.status_code == 200
    payload = CopilotChatResponse.model_validate(response.json())
    assert payload.mode == "demo"
    assert payload.tool_trace
    assert len(payload.tool_trace) <= MAX_TOOL_ITERATIONS
    tools = [item.tool for item in payload.tool_trace]
    assert "web_search" in tools
    assert tools.count("get_financials") >= 2
    assert "get_pair_stats" in tools
    assert "| Ticker |" in payload.reply
    assert any(item.kind == "create_thesis" for item in payload.proposals)


def test_apply_create_thesis_proposal(isolated_data: Path) -> None:
    client = TestClient(app)
    proposal = CopilotProposal(
        id="create-1",
        kind="create_thesis",
        title="Create thesis",
        summary="Open the pair",
        create_thesis=CopilotCreateThesisDraft(
            title="NBIS / CRWV neocloud pair",
            market="AI / Neoclouds",
            core_thesis="Long the lower-leverage neocloud versus the higher-leverage peer.",
            contrarian_view="The leverage gap can close if CRWV refinances.",
            stance="relative_value",
            positions=[
                Position(ticker="NBIS", direction="long", leg_type="primary", role="primary"),
                Position(ticker="CRWV", direction="short", leg_type="hedge", role="hedge"),
            ],
            thesis_chart=ThesisChartSpec(title="NBIS / CRWV", formula="NBIS/CRWV", rebase=True),
            observables=[
                Observable(
                    id="inv-1",
                    kind="invalidation",
                    description="Leverage gap closes.",
                    rule_type="qualitative",
                )
            ],
        ),
    )
    response = client.post("/api/copilot/apply", json={"proposal": proposal.model_dump()})
    assert response.status_code == 200
    thesis = Thesis.model_validate(response.json()["thesis"])
    stored = load_thesis(thesis.slug)
    assert stored.title == "NBIS / CRWV neocloud pair"
    assert {item.ticker for item in stored.positions} == {"NBIS", "CRWV"}
    assert stored.thesis_chart is not None
    assert stored.thesis_chart.formula == "NBIS/CRWV"
    actions = [entry.action for entry in load_changelog(thesis.slug)]
    assert "copilot_created_thesis" in actions


def test_apply_update_thesis_and_locked_protection(isolated_data: Path) -> None:
    client = TestClient(app)
    slug = "ai-power-bottleneck"
    before = load_thesis(slug)
    proposal = CopilotProposal(
        id="update-1",
        kind="update_thesis",
        title="Update thesis",
        summary="Add a hedge leg",
        update_thesis=CopilotUpdateThesisDraft(
            slug=slug,
            add_positions=[Position(ticker="SMH", direction="short", leg_type="hedge", role="beta hedge")],
            thesis_chart=ThesisChartSpec(title="VRT / SMH", formula="VRT/SMH", rebase=True),
            add_observables=[
                Observable(
                    id="copilot-hedge",
                    kind="confirmation",
                    description="VRT/SMH relative strength holds.",
                    rule_type="qualitative",
                )
            ],
        ),
    )
    response = client.post("/api/copilot/apply", json={"proposal": proposal.model_dump()})
    assert response.status_code == 200
    updated = load_thesis(slug)
    assert any(item.ticker == "SMH" and item.direction == "short" for item in updated.positions)
    assert updated.thesis_chart is not None
    assert updated.thesis_chart.formula == "VRT/SMH"
    assert any(item.id == "copilot-hedge" for item in updated.observables)
    actions = [entry.action for entry in load_changelog(slug)]
    assert "copilot_updated_thesis" in actions
    assert len(updated.positions) == len(before.positions) + 1

    locked = updated.model_copy(update={"locked": True})
    save_thesis(locked)
    blocked = client.post("/api/copilot/apply", json={"proposal": proposal.model_dump()})
    assert blocked.status_code == 409
    still = load_thesis(slug)
    assert still.locked is True
    assert len(still.positions) == len(updated.positions)
