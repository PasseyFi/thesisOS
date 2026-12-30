"""Deterministic portfolio risk engine tests with synthetic returns."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from backend.main import app
from backend.models import Observable, Portfolio, PortfolioRiskReport, Thesis
from backend.risk_engine import (
    annualized_covariance,
    compute_portfolio_risk,
    compute_recommended_sizing,
    portfolio_volatility,
    risk_shares,
    signed_weight,
)
from backend.storage import load_changelog, load_portfolio, load_thesis, save_thesis


def _thesis(
    slug: str,
    positions: list[dict],
    *,
    conviction: str = "medium",
    status: str = "active",
) -> Thesis:
    return Thesis(
        slug=slug,
        title=slug,
        market="Test",
        theme_tags=["test"],
        status=status,  # type: ignore[arg-type]
        stance="bull",
        timeframe="6-12 months",
        core_thesis="Test thesis.",
        contrarian_view="Test bear case.",
        conviction=conviction,  # type: ignore[arg-type]
        positions=positions,  # type: ignore[arg-type]
        created_at="2026-12-23T00:00:00Z",
        updated_at="2026-12-23T00:00:00Z",
    )


def _returns_from_cov(cov: np.ndarray, n: int = 252, seed: int = 7) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    draws = rng.multivariate_normal(np.zeros(cov.shape[0]), cov / 252.0, size=n)
    index = pd.bdate_range("2026-01-01", periods=n).strftime("%Y-%m-%d")
    return pd.DataFrame(draws, index=index)


def test_portfolio_vol_matches_quadratic_form() -> None:
    daily_cov = np.array([[0.0004, 0.0001], [0.0001, 0.0009]])
    returns = _returns_from_cov(daily_cov)
    returns.columns = ["AAA", "BBB"]
    cov = annualized_covariance(returns).to_numpy()
    weights = np.array([0.20, 0.10])
    expected = float(np.sqrt(weights.T @ cov @ weights))
    assert portfolio_volatility(weights, cov) == expected

    thesis = _thesis(
        "alpha",
        [
            {"ticker": "AAA", "direction": "long", "size_pct": 20.0},
            {"ticker": "BBB", "direction": "long", "size_pct": 10.0},
        ],
    )
    report = compute_portfolio_risk(
        [thesis],
        Portfolio(cash_pct=70.0, allocations=[], updated_at="2026-12-23T00:00:00Z"),
        returns=returns,
        last_prices={"AAA": 10.0, "BBB": 20.0},
        benchmark_changes=pd.DataFrame(),
    )
    assert report.portfolio_vol_pct == round(expected * 100.0, 4)


def test_risk_share_sums_to_one_hundred() -> None:
    daily_cov = np.array([[0.0004, 0.00012], [0.00012, 0.0005]])
    returns = _returns_from_cov(daily_cov, seed=11)
    returns.columns = ["AAA", "BBB"]
    cov = annualized_covariance(returns).to_numpy()
    weights = np.array([0.15, 0.10])
    shares = risk_shares(weights, cov)
    assert shares.sum() == np.float64(1.0) or abs(float(shares.sum()) - 1.0) < 1e-9

    thesis = _thesis(
        "alpha",
        [
            {"ticker": "AAA", "direction": "long", "size_pct": 15.0},
            {"ticker": "BBB", "direction": "long", "size_pct": 10.0},
        ],
    )
    report = compute_portfolio_risk(
        [thesis],
        Portfolio(cash_pct=75.0, allocations=[], updated_at="2026-12-23T00:00:00Z"),
        returns=returns,
        last_prices={"AAA": 10.0, "BBB": 20.0},
        benchmark_changes=pd.DataFrame(),
    )
    assert abs(sum(row.risk_share_pct for row in report.positions) - 100.0) < 0.05


def test_hedged_pair_has_lower_vol_than_long_long() -> None:
    rng = np.random.default_rng(3)
    factor = rng.normal(0.0, 0.012, size=180)
    noise_a = rng.normal(0.0, 0.003, size=180)
    noise_b = rng.normal(0.0, 0.003, size=180)
    index = pd.bdate_range("2026-01-01", periods=180).strftime("%Y-%m-%d")
    returns = pd.DataFrame({"AAA": factor + noise_a, "BBB": factor + noise_b}, index=index)
    assert float(returns.corr().loc["AAA", "BBB"]) > 0.7

    long_long = _thesis(
        "pair",
        [
            {"ticker": "AAA", "direction": "long", "size_pct": 20.0},
            {"ticker": "BBB", "direction": "long", "size_pct": 20.0},
        ],
    )
    hedged = _thesis(
        "pair",
        [
            {"ticker": "AAA", "direction": "long", "size_pct": 20.0},
            {"ticker": "BBB", "direction": "short", "size_pct": 20.0},
        ],
    )
    book = Portfolio(cash_pct=60.0, allocations=[], updated_at="2026-12-23T00:00:00Z")
    long_report = compute_portfolio_risk(
        [long_long],
        book,
        returns=returns,
        last_prices={"AAA": 10.0, "BBB": 10.0},
        benchmark_changes=pd.DataFrame(),
    )
    hedge_report = compute_portfolio_risk(
        [hedged],
        book,
        returns=returns,
        last_prices={"AAA": 10.0, "BBB": 10.0},
        benchmark_changes=pd.DataFrame(),
    )
    assert hedge_report.portfolio_vol_pct < long_report.portfolio_vol_pct
    assert signed_weight(20.0, "short") == -0.20


def test_inverse_vol_underweights_higher_vol_and_respects_caps() -> None:
    vols = np.array([0.20, 0.40])
    cov = np.diag(vols**2)
    current = np.array([0.10, 0.10])
    convictions = np.array([1.0, 1.0])
    recommended, projected, capped = compute_recommended_sizing(
        current_signed=current,
        vols=vols,
        cov=cov,
        convictions=convictions,
        target_vol_pct=12.0,
        mode="inverse_vol",
        max_gross_pct=100.0,
        max_single_pos_pct=50.0,
    )
    assert abs(recommended[0]) > abs(recommended[1])
    assert projected <= 12.0 + 1e-6
    assert capped is False

    tight, tight_vol, tight_capped = compute_recommended_sizing(
        current_signed=current,
        vols=vols,
        cov=cov,
        convictions=convictions,
        target_vol_pct=25.0,
        mode="inverse_vol",
        max_gross_pct=30.0,
        max_single_pos_pct=20.0,
    )
    assert tight_capped is True
    assert float(np.abs(tight).sum()) * 100.0 <= 30.0 + 1e-6
    assert all(abs(weight) * 100.0 <= 20.0 + 1e-6 for weight in tight)
    assert tight_vol < 25.0


def test_unsized_active_thesis_appears_and_can_be_sized() -> None:
    daily_cov = np.array([[0.0004]])
    returns = _returns_from_cov(daily_cov, seed=4)
    returns.columns = ["TLT"]
    thesis = _thesis(
        "duration",
        [{"ticker": "TLT", "direction": "long", "size_pct": 0.0}],
        status="active",
    )
    report = compute_portfolio_risk(
        [thesis],
        Portfolio(cash_pct=100.0, allocations=[], updated_at="2026-12-23T00:00:00Z"),
        returns=returns,
        last_prices={"TLT": 80.0},
        benchmark_changes=pd.DataFrame(),
    )
    assert [row.ticker for row in report.positions] == ["TLT"]
    assert report.positions[0].current_size_pct == 0.0
    assert report.positions[0].recommended_size_pct > 0
    assert report.correlation_matrix.tickers == ["TLT"]


def test_apply_sizing_persists_weights_and_changelog(isolated_data: Path, monkeypatch) -> None:
    thesis = load_thesis("copper-structural-deficit")
    save_thesis(thesis)

    def fake_returns(tickers, lookback=126):
        del lookback
        names = [ticker.upper() for ticker in tickers]
        rng = np.random.default_rng(5)
        index = pd.bdate_range("2026-01-01", periods=130).strftime("%Y-%m-%d")
        frame = pd.DataFrame({name: rng.normal(0.0, 0.01, size=130) for name in names}, index=index)
        prices = {name: 40.0 for name in names}
        return frame, prices, []

    def fake_benchmarks(lookback=126):
        del lookback
        rng = np.random.default_rng(9)
        index = pd.bdate_range("2026-01-01", periods=130).strftime("%Y-%m-%d")
        frame = pd.DataFrame(
            {
                "SPY": rng.normal(0.0, 0.01, size=130),
                "US10Y": rng.normal(0.0, 0.03, size=130),
                "DXY": rng.normal(0.0, 0.004, size=130),
                "WTI": rng.normal(0.0, 0.015, size=130),
            },
            index=index,
        )
        return frame, []

    monkeypatch.setattr("backend.risk_engine.load_return_frame", fake_returns)
    monkeypatch.setattr("backend.risk_engine.load_benchmark_changes", fake_benchmarks)

    client = TestClient(app)
    preview = client.get("/api/portfolio/risk?target_vol=12&mode=inverse_vol&max_gross=100")
    assert preview.status_code == 200
    planned = PortfolioRiskReport.model_validate(preview.json())
    recommended = {
        (row.thesis_slug, row.ticker): row.recommended_size_pct for row in planned.positions
    }
    response = client.post(
        "/api/portfolio/apply-sizing",
        json={"target_vol_pct": 12.0, "mode": "inverse_vol", "max_gross_pct": 100.0},
    )
    assert response.status_code == 200
    report = PortfolioRiskReport.model_validate(response.json())
    assert report.positions
    copper = load_thesis("copper-structural-deficit")
    for position in copper.positions:
        if position.ticker not in {ticker for slug, ticker in recommended if slug == copper.slug}:
            continue
        assert position.size_pct == recommended[(copper.slug, position.ticker)]
    stored = load_portfolio()
    invested = round(sum(row.size_pct for row in stored.allocations), 4)
    assert stored.cash_pct == round(100.0 - invested, 4)
    actions = [entry.action for entry in load_changelog("copper-structural-deficit")]
    assert "vol_target_rebalance" in actions
    ai_actions = [entry.action for entry in load_changelog("ai-power-bottleneck")]
    assert "vol_target_rebalance" in ai_actions


def test_same_thesis_legs_are_excluded_from_high_corr_pairs() -> None:
    rng = np.random.default_rng(21)
    factor = rng.normal(0.0, 0.012, size=180)
    index = pd.bdate_range("2026-01-01", periods=180).strftime("%Y-%m-%d")
    returns = pd.DataFrame(
        {
            "TLT": factor + rng.normal(0.0, 0.002, size=180),
            "IEF": factor + rng.normal(0.0, 0.002, size=180),
            "FCX": rng.normal(0.0, 0.015, size=180),
        },
        index=index,
    )
    assert float(returns.corr().loc["TLT", "IEF"]) > 0.7
    bonds = _thesis(
        "duration",
        [
            {"ticker": "TLT", "direction": "long", "size_pct": 15.0},
            {"ticker": "IEF", "direction": "long", "size_pct": 15.0},
        ],
    )
    copper = _thesis("copper", [{"ticker": "FCX", "direction": "long", "size_pct": 20.0}])
    report = compute_portfolio_risk(
        [bonds, copper],
        Portfolio(cash_pct=50.0, allocations=[], updated_at="2026-12-23T00:00:00Z"),
        returns=returns,
        last_prices={"TLT": 90.0, "IEF": 95.0, "FCX": 40.0},
        benchmark_changes=pd.DataFrame(),
    )
    flagged = {(pair.ticker_a, pair.ticker_b) for pair in report.high_corr_pairs}
    assert ("IEF", "TLT") not in flagged
    assert ("TLT", "IEF") not in flagged
    assert report.thesis_correlation_matrix.slugs == ["duration", "copper"]
    assert len(report.theses) == 2
    assert abs(sum(row.recommended_risk_share_pct for row in report.positions) - 100.0) < 0.2


def test_thesis_row_carries_status_last_check_and_broken_count() -> None:
    daily_cov = np.array([[0.0004]])
    returns = _returns_from_cov(daily_cov, seed=8)
    returns.columns = ["VRT"]
    thesis = Thesis(
        slug="ai-power",
        title="AI Power",
        market="Test",
        theme_tags=["test"],
        status="active",
        stance="bull",
        timeframe="6-12 months",
        core_thesis="Test thesis.",
        contrarian_view="Test bear case.",
        conviction="high",
        positions=[{"ticker": "VRT", "direction": "long", "size_pct": 22.0}],  # type: ignore[arg-type]
        observables=[
            Observable(
                id="inv-1",
                kind="invalidation",
                description="Power bottleneck clears.",
                rule_type="qualitative",
                status="broken",
                last_checked="2026-12-30T01:00:00Z",
            ),
            Observable(
                id="conf-1",
                kind="confirmation",
                description="Backlog holds.",
                rule_type="qualitative",
                status="holding",
                last_checked="2026-12-30T02:00:00Z",
            ),
        ],
        created_at="2026-12-23T00:00:00Z",
        updated_at="2026-12-23T00:00:00Z",
    )
    report = compute_portfolio_risk(
        [thesis],
        Portfolio(cash_pct=78.0, allocations=[], updated_at="2026-12-23T00:00:00Z"),
        returns=returns,
        last_prices={"VRT": 100.0},
        benchmark_changes=pd.DataFrame(),
    )
    row = report.theses[0]
    assert row.status == "broken"
    assert row.last_checked == "2026-12-30T02:00:00Z"
    assert row.observables_total == 2
    assert row.observables_broken == 1
    assert row.recommended_capital_weight_pct > 0
