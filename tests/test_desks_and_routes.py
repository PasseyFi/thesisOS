"""Demo-mode desks and Phase 2 routes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.config import use_mock_llm
from backend.desks.analyst import ingest_source
from backend.desks.red_team import stress_test_thesis
from backend.desks.risk_pm import evaluate_portfolio_fit
from backend.desks.watchtower import interrogate_thesis
from backend.main import app
from backend.models import InboxClaim, RedTeamReport, RiskPMReport, SourceMeta, WatchtowerReport
from backend.storage import load_changelog, load_portfolio, load_thesis


def test_demo_mode_desks_run_without_api_key(isolated_data: Path) -> None:
    assert use_mock_llm() is True
    thesis = load_thesis("copper-structural-deficit")
    red = stress_test_thesis(thesis)
    risk = evaluate_portfolio_fit(thesis, load_portfolio())
    watch = interrogate_thesis(thesis)
    RedTeamReport.model_validate(red.model_dump())
    RiskPMReport.model_validate(risk.model_dump())
    WatchtowerReport.model_validate(watch.model_dump())
    assert red.proposed_observables
    assert risk.cash_pct == 28.0
    assert watch.observables
    assert all(item.rule_type != "price_rule" or item.last_checked for item in watch.observables)

    ingested = ingest_source(
        "Uranium term contracting is tightening as reactor restarts outpace mine supply. CCJ and URA are the liquid expressions.",
        SourceMeta(
            title="Uranium Term Market Note",
            author="Demo Desk",
            source_type="research",
            date="2026-12-22",
            url="https://example.com/uranium-term",
        ),
    )
    claims = ingested.claims
    assert claims
    InboxClaim.model_validate(claims[0].model_dump())
    assert claims[0].url == "https://example.com/uranium-term"
    assert claims[0].relationship == "new"
    assert claims[0].target_thesis_slug is None
    assert claims[0].suggested_observables
    assert claims[0].theme_tags
    assert claims[0].tickers
    assert all(item.direction in {"long", "short"} for item in claims[0].tickers)
    assert ingested.execution.mode == "demo"


def test_cio_routes_append_changelog(isolated_data: Path) -> None:
    client = TestClient(app)
    before = len(load_changelog("copper-structural-deficit"))

    red = client.post("/api/theses/copper-structural-deficit/red-team")
    assert red.status_code == 200
    RedTeamReport.model_validate(red.json())

    risk = client.post("/api/theses/copper-structural-deficit/risk-check")
    assert risk.status_code == 200
    RiskPMReport.model_validate(risk.json())

    watch = client.post("/api/theses/copper-structural-deficit/watchtower")
    assert watch.status_code == 200
    WatchtowerReport.model_validate(watch.json())

    alerts = client.get("/api/alerts")
    assert alerts.status_code == 200
    assert any(item["thesis_slug"] == "ai-power-bottleneck" for item in alerts.json())

    after = load_changelog("copper-structural-deficit")
    assert len(after) == before + 3
    assert {entry.action for entry in after[-3:]} <= {"red_team_run", "risk_check", "watchtower_run", "invalidation_broken"}


def test_cio_can_patch_thesis_fields(isolated_data: Path) -> None:
    client = TestClient(app)
    thesis = load_thesis("copper-structural-deficit")
    remaining = [item.model_dump() for item in thesis.observables[1:]]
    remaining.append(
        {
            "id": "copper-edit-new",
            "kind": "confirmation",
            "description": "LME copper stocks keep falling versus the prior quarter.",
            "rule_type": "qualitative",
            "ticker": None,
            "operator": None,
            "threshold": None,
            "days": 1,
            "status": "holding",
            "evidence": "",
            "last_checked": None,
        }
    )
    positions = [item.model_dump() for item in thesis.positions if item.ticker != "COPX"]
    positions.append(
        {
            "ticker": "SCCO",
            "direction": "long",
            "size_pct": 0.0,
            "role": "added by CIO",
            "entry_price": None,
            "invalidation_price": None,
        }
    )
    response = client.patch(
        "/api/theses/copper-structural-deficit",
        json={
            "title": "Copper Structural Deficit, revised",
            "core_thesis": "Copper mine supply is still lagging grid and electrification demand.",
            "contrarian_view": "Mine restarts can refill concentrate faster than the grid bid.",
            "theme_tags": ["copper", "electrification"],
            "observables": remaining,
            "positions": positions,
        },
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["title"] == "Copper Structural Deficit, revised"
    assert updated["core_thesis"].startswith("Copper mine supply")
    assert updated["contrarian_view"].startswith("Mine restarts")
    assert updated["theme_tags"] == ["copper", "electrification"]
    assert any(item["id"] == "copper-edit-new" for item in updated["observables"])
    assert {item["ticker"] for item in updated["positions"]} == {"FCX", "SCCO"}
    assert load_changelog("copper-structural-deficit")[-1].action == "thesis_edited"
