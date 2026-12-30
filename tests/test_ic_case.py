"""Tool registry, macro aliases, search fallback, and Build IC Case."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.desks.research import (
    _discipline_expression,
    _discipline_risk,
    build_ic_case,
    render_dossier_html,
)
from backend.main import app
from backend.market_data import evaluate_price_rule, resolve_symbol
from backend.models import (
    Catalyst,
    ExpressionStrategy,
    IcExpressionDraft,
    IcRiskDraft,
    KeyFact,
    MarketHistory,
    Observable,
    PairStats,
    Position,
    PriceBar,
    Thesis,
    ThesisChartSpec,
    ThesisCharts,
    TickerSnapshot,
)
from backend.storage import load_changelog, load_thesis, save_thesis
from backend.tools.market_data import build_thesis_charts, pair_stats_from_history, parse_chart_formula, rebase_points
from backend.tools.registry import ToolRegistry, reset_registry
from backend.tools import web_search


def _history(ticker: str, closes: list[float]) -> MarketHistory:
    bars = [PriceBar(date=f"2026-06-{index + 1:02d}", close=close) for index, close in enumerate(closes)]
    return MarketHistory(
        ticker=ticker,
        bars=bars,
        last_close=closes[-1],
        as_of=bars[-1].date,
        source="yfinance",
    )


def _candidate() -> Thesis:
    return Thesis(
        slug="uranium-ic-candidate",
        title="Uranium Term Contracting Deficit",
        market="Commodities",
        theme_tags=["commodities"],
        status="candidate",
        stance="bull",
        timeframe="6-18 months",
        core_thesis="Reactor restarts are tightening term uranium contracting. CCJ and URA are the liquid expressions.",
        contrarian_view="Utilities can defer contracting and mine restarts can refill supply.",
        positions=[
            Position(ticker="CCJ", direction="long", size_pct=0.0, role="candidate expression"),
            Position(ticker="URA", direction="long", size_pct=0.0, role="candidate expression"),
        ],
        observables=[
            Observable(
                id="u-1",
                kind="confirmation",
                description="Term prices stall and the thesis is invalidated.",
                rule_type="qualitative",
            )
        ],
        created_at="2026-12-22T00:00:00Z",
        updated_at="2026-12-22T00:00:00Z",
    )


def test_registry_lists_builtins_and_empty_mcp(isolated_data: Path) -> None:
    reset_registry()
    registry = ToolRegistry()
    names = {item["name"] for item in registry.list_tools()}
    assert {"web_search", "get_ticker_snapshot", "get_pair_stats", "evaluate_price_rule"} <= names
    assert all(item["source"] == "builtin" for item in registry.list_tools())
    assert registry.warnings == []


def test_macro_alias_resolves_in_price_rule() -> None:
    assert resolve_symbol("US10Y") == "^TNX"
    observable = Observable(
        id="us10y",
        kind="invalidation",
        description="US10Y > 4.5 for 5 days",
        rule_type="price_rule",
        ticker="US10Y",
        operator="gt",
        threshold=4.5,
        days=5,
    )
    result = evaluate_price_rule(observable, _history("US10Y", [4.6, 4.7, 4.8, 4.9, 5.0]))
    assert result.status == "broken"
    assert "US10Y (^TNX)" in result.evidence


def test_pair_stats_from_aligned_history() -> None:
    left = _history("CCJ", [10.0, 11.0, 12.0, 11.5, 13.0])
    right = _history("SPY", [100.0, 101.0, 102.0, 101.5, 103.0])
    stats = pair_stats_from_history("CCJ", "SPY", left, right)
    PairStats.model_validate(stats.model_dump())
    assert stats.ticker == "CCJ"
    assert stats.benchmark == "SPY"
    assert stats.correlation_6m is not None
    assert stats.beta_6m is not None
    assert stats.rel_return_6m_pct is not None


def test_web_search_falls_back_to_duckduckgo(isolated_data: Path, monkeypatch) -> None:
    def boom(*_args, **_kwargs):
        raise RuntimeError("paid search down")

    monkeypatch.setattr(web_search, "_settings_search", lambda: ("tavily", "tvly-test"))
    monkeypatch.setattr(web_search, "_tavily", boom)
    monkeypatch.setattr(
        web_search,
        "_duckduckgo",
        lambda query, max_results: [
            web_search.SearchResult(title="Fallback hit", url="https://example.com", snippet=query)
        ],
    )
    results = web_search.search_web("uranium term contracting", max_results=3)
    assert results
    assert results[0].title == "Fallback hit"


def test_build_ic_case_types_observables_and_pair(isolated_data: Path, monkeypatch) -> None:
    reset_registry()
    monkeypatch.setattr(
        "backend.desks.research.get_registry",
        lambda: ToolRegistry(),
    )
    monkeypatch.setattr(
        "backend.tools.registry.search_web",
        lambda query, max_results=5: [],
    )
    thesis = _candidate()
    save_thesis(thesis)
    built = build_ic_case(thesis)
    assert built.ic_case_built is True
    assert built.status == "watching"
    assert built.key_facts
    assert built.expression_strategy is not None
    ExpressionStrategy.model_validate(built.expression_strategy.model_dump())
    assert built.thesis_chart is not None
    assert parse_chart_formula(built.thesis_chart.formula)[1]
    assert built.expression_strategy.structure == "directional"
    assert all(position.leg_type == "primary" for position in built.positions)
    assert all(position.size_pct == 0.0 for position in built.positions)
    assert len(built.core_thesis.split()) <= 55
    assert 1 <= len(built.key_facts) <= 4
    assert all(len(fact.claim.split()) <= 22 for fact in built.key_facts)
    assert len(built.catalysts) <= 3
    invalidations = [item for item in built.observables if item.kind == "invalidation"]
    assert 2 <= len(invalidations) <= 3
    assert all(item.kind == "invalidation" for item in invalidations)
    assert all(len(item.description.split()) <= 20 for item in built.observables)
    assert sum(1 for item in built.observables if item.kind == "entry") <= 1
    assert 1 <= sum(1 for item in built.observables if item.kind == "confirmation") <= 2
    html = render_dossier_html(built, ThesisCharts())
    assert "Key facts" in html
    assert "Core thesis" in html
    assert "Legs, rebased to 100" in html
    assert "Thesis invalidation" in html
    assert "Bear case" not in html
    assert "pre-mortem" not in html.lower()
    assert "/static/dossier-charts.js" in html
    assert html.index("Core thesis") < html.index("Thesis invalidation") < html.index("Expression &amp; hedge")

    client = TestClient(app)
    response = client.post("/api/theses/uranium-ic-candidate/build-ic-case")
    assert response.status_code == 200
    payload = Thesis.model_validate(response.json())
    assert payload.ic_case_built is True
    stored = load_thesis("uranium-ic-candidate")
    assert stored.status == "watching"
    actions = [entry.action for entry in load_changelog("uranium-ic-candidate")]
    assert "ic_case_built" in actions
    export = client.get("/api/theses/uranium-ic-candidate/export-html")
    assert export.status_code == 200
    assert "text/html" in export.headers["content-type"]
    assert "Catalyst calendar" in export.text
    assert "Core thesis" in export.text
    assert "Legs, rebased to 100" in export.text


def _word_count(text: str) -> int:
    return len([part for part in text.split() if part])


def test_build_ic_case_does_not_force_price_rule_on_equity_candidate(isolated_data: Path, monkeypatch) -> None:
    reset_registry()
    monkeypatch.setattr("backend.desks.research.get_registry", lambda: ToolRegistry())
    monkeypatch.setattr("backend.tools.registry.search_web", lambda query, max_results=5: [])
    built = build_ic_case(_candidate())
    assert all(item.rule_type != "price_rule" for item in built.observables)
    assert built.expression_strategy is not None
    assert built.expression_strategy.structure == "directional"


def test_discipline_trims_verbose_copy_and_drops_fake_bond_stops() -> None:
    thesis = Thesis(
        slug="tactical-long-us-treasuries-on-turbulence-bull-flattening",
        title="Tactical Long US Treasuries on Turbulence Bull Flattening",
        market="US Rates",
        theme_tags=["us-rates"],
        status="watching",
        stance="bull",
        timeframe="3-6 months",
        core_thesis="Long duration.",
        contrarian_view="Supply risk.",
        positions=[
            Position(ticker="TLT", direction="long", size_pct=0.0, role="primary"),
            Position(ticker="IEF", direction="long", size_pct=0.0, role="primary"),
            Position(ticker="SHY", direction="short", size_pct=0.0, role="hedge", leg_type="hedge"),
        ],
        created_at="2026-12-22T00:00:00Z",
        updated_at="2026-12-22T00:00:00Z",
    )
    verbose = " ".join(["liquidity"] * 80)
    expression = IcExpressionDraft(
        core_thesis=f"{verbose}. Extra sentence that should be cut. Third sentence.",
        key_facts=[
            KeyFact(claim=" ".join(["buyback"] * 30), source_title="Tape", url="https://example.com"),
            KeyFact(claim="Curve flattened in December.", source_title="Tape", url="https://example.com"),
            KeyFact(claim="Ten-year yield tagged 5 percent.", source_title="Tape", url="https://example.com"),
        ],
        expression_strategy=ExpressionStrategy(
            structure="basket",
            rationale="Long TLT and IEF versus short SHY as a clever curve hedge.",
            hedge_rationale="Short SHY hedges parallel rate risk.",
        ),
        positions=thesis.positions,
        catalysts=[
            Catalyst(date_or_window="Jan 2027", event="Refunding", expected_impact="Supply check"),
            Catalyst(date_or_window="Mar 2027", event="FOMC SEP", expected_impact="Dots"),
            Catalyst(date_or_window="Monthly", event="CPI", expected_impact="Inflation"),
            Catalyst(date_or_window="Q2 2027", event="Liquidity trough", expected_impact="Demand"),
        ],
    )
    cleaned = _discipline_expression(thesis, expression)
    assert _word_count(cleaned.core_thesis) <= 55
    assert all(_word_count(fact.claim) <= 22 for fact in cleaned.key_facts)
    assert len(cleaned.catalysts) <= 3
    assert cleaned.expression_strategy.structure == "directional"
    assert all(position.ticker != "SHY" for position in cleaned.positions)
    assert all(position.leg_type == "primary" for position in cleaned.positions)

    risk = IcRiskDraft(
        contrarian_view=verbose,
        observables=[
            Observable(
                id="entry-noise",
                kind="entry",
                description="TLT closes above 80.50, only 0.6 percent from spot.",
                rule_type="price_rule",
                ticker="TLT",
                operator="gt",
                threshold=80.5,
                days=2,
            ),
            Observable(
                id="stop-52w",
                kind="invalidation",
                description="TLT closes below 76 near the 52-week low.",
                rule_type="price_rule",
                ticker="TLT",
                operator="lt",
                threshold=76.0,
                days=2,
            ),
            Observable(
                id="yield-ceiling",
                kind="invalidation",
                description="US10Y holds above 5.25 as hike pricing returns.",
                rule_type="price_rule",
                ticker="US10Y",
                operator="gt",
                threshold=5.25,
                days=5,
            ),
        ],
    )
    disciplined = _discipline_risk(
        thesis,
        risk,
        {"snapshots": [{"ticker": "TLT", "price": 79.98, "low_52w": 76.17}]},
    )
    assert all(item.id != "stop-52w" for item in disciplined.observables)
    assert all(item.id != "entry-noise" for item in disciplined.observables)
    assert any(item.ticker == "US10Y" and item.rule_type == "price_rule" for item in disciplined.observables)
    assert len([line for line in disciplined.contrarian_view.splitlines() if line.strip()]) == 3


def test_thesis_charts_rebase_legs_and_macro_context(isolated_data: Path, monkeypatch) -> None:
    histories = {
        "TLT": _history("TLT", [80.0, 82.0, 81.0]),
        "IEF": _history("IEF", [90.0, 91.0, 90.5]),
        "SHY": _history("SHY", [82.0, 82.2, 82.1]),
        "SPY": _history("SPY", [500.0, 505.0, 510.0]),
        "US10Y": _history("US10Y", [4.6, 4.4, 4.3]),
    }

    def fake_history(ticker: str, lookback_days: int = 183) -> MarketHistory:
        return histories.get(ticker.upper(), _history(ticker, [10.0, 11.0, 12.0]))

    def fake_snapshot(ticker: str) -> TickerSnapshot:
        history = fake_history(ticker)
        closes = [bar.close for bar in history.bars]
        return TickerSnapshot(
            ticker=ticker.upper(),
            price=closes[-1],
            low_52w=min(closes),
            high_52w=max(closes),
        )

    monkeypatch.setattr("backend.tools.market_data.get_price_history", fake_history)
    monkeypatch.setattr("backend.tools.market_data.get_ticker_snapshot", fake_snapshot)
    monkeypatch.setattr("backend.tools.market_data.prefetch_price_histories", lambda *args, **kwargs: {})

    thesis = load_thesis("tactical-long-us-treasuries-on-turbulence-bull-flattening")
    charts = build_thesis_charts(thesis)
    ThesisCharts.model_validate(charts.model_dump())
    tickers = {series.ticker for series in charts.legs}
    assert {"TLT", "IEF", "SPY"} <= tickers
    for series in charts.legs:
        assert series.points
        assert series.points[0].value == 100.0
    assert charts.context is not None
    assert charts.context.kind == "macro"
    assert charts.context.series[0].ticker == "US10Y"
    assert charts.context.series[0].points[0].value == 4.6
    assert {item.ticker for item in charts.ranges} >= {"TLT", "IEF"}

    rebased = rebase_points(histories["TLT"])
    assert rebased[0].value == 100.0
    assert rebased[-1].value == 101.25

    client = TestClient(app)
    response = client.get("/api/theses/tactical-long-us-treasuries-on-turbulence-bull-flattening/charts")
    assert response.status_code == 200
    payload = ThesisCharts.model_validate(response.json())
    assert payload.context is not None
    assert payload.context.kind == "macro"
    assert any(series.ticker == "SPY" for series in payload.legs)


def test_parse_chart_formula_accepts_ratio_and_overlay() -> None:
    assert parse_chart_formula("VRT/SMH") == ("ratio", ["VRT", "SMH"])
    assert parse_chart_formula("VRT / SMH") == ("ratio", ["VRT", "SMH"])
    assert parse_chart_formula("US10Y") == ("series", ["US10Y"])
    assert parse_chart_formula("VRT, SMH, SPY") == ("series", ["VRT", "SMH", "SPY"])
    assert parse_chart_formula("Fed dots") == ("", [])
    assert parse_chart_formula("VRT SMH") == ("", [])
    assert parse_chart_formula("VRT/SMH/SPY") == ("", [])


def test_thesis_charts_honor_llm_formula(isolated_data: Path, monkeypatch) -> None:
    histories = {
        "VRT": _history("VRT", [80.0, 88.0, 92.0]),
        "SMH": _history("SMH", [200.0, 202.0, 204.0]),
        "SPY": _history("SPY", [500.0, 505.0, 510.0]),
    }

    def fake_history(ticker: str, lookback_days: int = 183) -> MarketHistory:
        return histories.get(ticker.upper(), _history(ticker, [10.0, 11.0, 12.0]))

    def fake_snapshot(ticker: str) -> TickerSnapshot:
        history = fake_history(ticker)
        closes = [bar.close for bar in history.bars]
        return TickerSnapshot(
            ticker=ticker.upper(),
            price=closes[-1],
            low_52w=min(closes),
            high_52w=max(closes),
        )

    monkeypatch.setattr("backend.tools.market_data.get_price_history", fake_history)
    monkeypatch.setattr("backend.tools.market_data.get_ticker_snapshot", fake_snapshot)
    monkeypatch.setattr("backend.tools.market_data.prefetch_price_histories", lambda *args, **kwargs: {})

    thesis = load_thesis("tactical-long-us-treasuries-on-turbulence-bull-flattening")
    thesis = thesis.model_copy(
        update={
            "thesis_chart": ThesisChartSpec(
                title="Electrification vs semiconductors",
                formula="VRT/SMH",
                rebase=True,
                note="Power equipment versus the chip complex.",
            )
        }
    )
    charts = build_thesis_charts(thesis)
    assert charts.context is not None
    assert charts.context.kind == "thesis"
    assert charts.context.title == "Electrification vs semiconductors"
    assert charts.context.series[0].ticker == "VRT / SMH"
    assert charts.context.series[0].points[0].value == 100.0
    assert charts.context.note == "Power equipment versus the chip complex."
