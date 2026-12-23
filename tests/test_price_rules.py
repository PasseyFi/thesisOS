"""Deterministic price_rule evaluation. No LLM, no live candles required."""

from __future__ import annotations

from backend.market_data import evaluate_price_rule
from backend.models import MarketHistory, Observable, PriceBar


def _history(closes: list[float], ticker: str = "VRT") -> MarketHistory:
    bars = [PriceBar(date=f"2026-12-{index + 1:02d}", close=close) for index, close in enumerate(closes)]
    return MarketHistory(
        ticker=ticker,
        bars=bars,
        last_close=closes[-1],
        as_of=bars[-1].date,
        source="yfinance",
    )


def test_lt_rule_breaks_invalidation_after_n_days() -> None:
    observable = Observable(
        id="inv",
        kind="invalidation",
        description="VRT < 96 for 3 days",
        rule_type="price_rule",
        ticker="VRT",
        operator="lt",
        threshold=96.0,
        days=3,
    )
    result = evaluate_price_rule(observable, _history([100.0, 95.0, 94.0, 93.0]))
    assert result.status == "broken"
    assert "rule fired" in result.evidence


def test_lt_rule_holds_when_window_is_not_breached() -> None:
    observable = Observable(
        id="inv",
        kind="invalidation",
        description="VRT < 96 for 3 days",
        rule_type="price_rule",
        ticker="VRT",
        operator="lt",
        threshold=96.0,
        days=3,
    )
    result = evaluate_price_rule(observable, _history([100.0, 97.0, 95.0, 98.0]))
    assert result.status == "holding"
    assert "rule holding" in result.evidence


def test_gt_rule_triggers_entry() -> None:
    observable = Observable(
        id="entry",
        kind="entry",
        description="FCX > 40 for 3 days",
        rule_type="price_rule",
        ticker="FCX",
        operator="gt",
        threshold=40.0,
        days=3,
    )
    result = evaluate_price_rule(observable, _history([39.0, 41.0, 42.0, 43.0], ticker="FCX"))
    assert result.status == "triggered"


def test_pct_below_high_rule() -> None:
    observable = Observable(
        id="dd",
        kind="invalidation",
        description="15% below 5-session high",
        rule_type="price_rule",
        ticker="VRT",
        operator="pct_below_high",
        threshold=15.0,
        days=5,
    )
    result = evaluate_price_rule(observable, _history([100.0, 99.0, 98.0, 90.0, 80.0]))
    assert result.status == "broken"


def test_qualitative_observable_is_not_evaluated_as_price_rule() -> None:
    observable = Observable(
        id="qual",
        kind="confirmation",
        description="Capex guidance remains in expansion",
        rule_type="qualitative",
        status="weakening",
        evidence="seed",
    )
    result = evaluate_price_rule(observable, _history([1.0, 1.0, 1.0]))
    assert result.status == "weakening"
    assert result.evidence == "seed"


def test_offline_history_does_not_rewrite_status() -> None:
    observable = Observable(
        id="inv",
        kind="invalidation",
        description="VRT < 96 for 3 days",
        rule_type="price_rule",
        ticker="VRT",
        operator="lt",
        threshold=96.0,
        days=3,
        status="holding",
        evidence="prior",
    )
    history = MarketHistory(
        ticker="VRT",
        bars=[PriceBar(date="2026-12-01", close=10.0)],
        last_close=10.0,
        as_of="2026-12-01",
        source="offline_fallback",
        error="offline",
    )
    result = evaluate_price_rule(observable, history)
    assert result.status == "holding"
    assert "not re-evaluated" in result.evidence
