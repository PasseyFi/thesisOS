"""Phase 1 verification: schemas, storage seed, and read routes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import MarketHistory, Portfolio, Thesis
from backend.storage import list_theses, load_portfolio


def test_seeded_workspaces_match_models(isolated_data: Path) -> None:
    theses = list_theses()
    slugs = {thesis.slug for thesis in theses}
    assert {
        "ai-power-bottleneck",
        "copper-structural-deficit",
        "us-curve-steepener",
    } <= slugs
    portfolio = load_portfolio()
    assert portfolio.cash_pct == 57.0
    sizes = {row.thesis_slug: row.size_pct for row in portfolio.allocations}
    assert sizes["ai-power-bottleneck"] == 23.0
    assert sizes["copper-structural-deficit"] == 20.0
    assert "us-curve-steepener" not in sizes


def test_read_routes_return_model_json(isolated_data: Path) -> None:
    client = TestClient(app)

    theses_response = client.get("/api/theses")
    assert theses_response.status_code == 200
    theses_payload = theses_response.json()
    assert isinstance(theses_payload, list)
    slugs = {item["slug"] for item in theses_payload}
    assert {
        "ai-power-bottleneck",
        "copper-structural-deficit",
        "us-curve-steepener",
    } <= slugs
    for item in theses_payload:
        Thesis.model_validate(item)

    portfolio_response = client.get("/api/portfolio")
    assert portfolio_response.status_code == 200
    Portfolio.model_validate(portfolio_response.json())

    market_response = client.get("/api/market/VRT")
    assert market_response.status_code == 200
    history = MarketHistory.model_validate(market_response.json())
    assert history.ticker == "VRT"
    assert history.source in {"yfinance", "offline_fallback"}
