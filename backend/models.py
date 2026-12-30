"""Canonical Pydantic v2 schemas shared by desks, storage, and the API."""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator


class Observable(BaseModel):
    id: str
    kind: Literal["entry", "invalidation", "confirmation"]
    description: str
    rule_type: Literal["price_rule", "qualitative"]
    # Optional deterministic Python rule evaluated by the Observables agent via yfinance:
    ticker: Optional[str] = None
    operator: Optional[Literal["lt", "gt", "pct_below_high"]] = None
    threshold: Optional[float] = None
    days: int = 1
    status: Literal["holding", "weakening", "broken", "triggered"] = "holding"
    evidence: str = ""
    last_checked: Optional[str] = None
    data_source: str = ""

    @field_validator("kind", mode="before")
    @classmethod
    def _coerce_kind(cls, value: object) -> object:
        raw = str(value or "").strip().lower()
        if raw in {"entry", "enter"}:
            return "entry"
        if raw in {"invalidation", "exit", "invalidate", "invalidation_exit", "kill", "stop"}:
            return "invalidation"
        if raw in {"confirmation", "confirm", "watch"}:
            return "confirmation"
        return value


AssetCategory = Literal["stock", "metals", "bonds", "misc"]

_BOND_TICKERS = {
    "TLT",
    "TLH",
    "TMF",
    "EDV",
    "VGLT",
    "SPTL",
    "TBT",
    "IEF",
    "IEI",
    "SHY",
    "SHV",
    "BIL",
    "SGOV",
    "VGSH",
    "VGIT",
    "VGLT",
    "GOVT",
    "TIP",
    "LQD",
    "HYG",
    "JNK",
    "BND",
    "AGG",
}
_METAL_TICKERS = {
    "GLD",
    "IAU",
    "SGOL",
    "SLV",
    "SIVR",
    "PPLT",
    "PALL",
    "GDX",
    "GDXJ",
    "SIL",
    "COPX",
    "CPER",
    "FCX",
    "SCCO",
    "NEM",
    "GOLD",
    "AEM",
    "WPM",
    "AA",
}
_MISC_TICKERS = {
    "UUP",
    "UDN",
    "DBC",
    "PDBC",
    "GSG",
    "USO",
    "UNG",
    "IBIT",
    "FBTC",
    "GBTC",
    "BITO",
    "ETHE",
    "VXX",
    "UVXY",
    "SVXY",
}


def infer_asset_category(ticker: str) -> AssetCategory:
    symbol = ticker.strip().upper()
    if not symbol:
        return "misc"
    if symbol in _BOND_TICKERS:
        return "bonds"
    if symbol in _METAL_TICKERS:
        return "metals"
    if symbol in _MISC_TICKERS:
        return "misc"
    return "stock"


def normalize_asset_category(value: object, ticker: str = "") -> AssetCategory:
    raw = str(value or "").strip().lower()
    aliases = {
        "stock": "stock",
        "stocks": "stock",
        "equity": "stock",
        "equities": "stock",
        "metal": "metals",
        "metals": "metals",
        "commodity": "metals",
        "commodities": "metals",
        "bond": "bonds",
        "bonds": "bonds",
        "rates": "bonds",
        "misc": "misc",
        "other": "misc",
    }
    if raw in aliases:
        return aliases[raw]  # type: ignore[return-value]
    return infer_asset_category(ticker)


class Position(BaseModel):
    ticker: str
    direction: Literal["long", "short"] = "long"
    size_pct: float = 0.0  # % of total portfolio (0-100)
    role: str = ""
    entry_price: Optional[float] = None
    invalidation_price: Optional[float] = None
    leg_type: Literal["primary", "hedge"] = "primary"
    rationale: str = ""
    category: AssetCategory = "misc"

    @model_validator(mode="before")
    @classmethod
    def _default_category(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        ticker = str(value.get("ticker") or "")
        if "category" not in value or value.get("category") in {None, ""}:
            return {**value, "category": infer_asset_category(ticker)}
        return {**value, "category": normalize_asset_category(value.get("category"), ticker)}


class KeyFact(BaseModel):
    claim: str
    source_title: str = "Research"
    url: str = ""

    @model_validator(mode="before")
    @classmethod
    def _coerce_fact(cls, value: object) -> object:
        if isinstance(value, str):
            claim = value.strip()
            return {"claim": claim, "source_title": "Research", "url": ""}
        if isinstance(value, dict):
            claim = str(
                value.get("claim")
                or value.get("text")
                or value.get("fact")
                or value.get("bullet")
                or value.get("summary")
                or ""
            ).strip()
            source = str(
                value.get("source_title") or value.get("source") or value.get("title") or "Research"
            ).strip()
            url = str(value.get("url") or value.get("link") or "").strip()
            return {"claim": claim, "source_title": source or "Research", "url": url}
        return value


class Catalyst(BaseModel):
    date_or_window: str
    event: str
    expected_impact: str

    @model_validator(mode="before")
    @classmethod
    def _coerce_catalyst(cls, value: object) -> object:
        if isinstance(value, str):
            event = value.strip()
            return {"date_or_window": "", "event": event, "expected_impact": ""}
        if isinstance(value, dict):
            event = str(value.get("event") or value.get("text") or value.get("catalyst") or "").strip()
            window = str(value.get("date_or_window") or value.get("date") or value.get("window") or "").strip()
            impact = str(value.get("expected_impact") or value.get("impact") or "").strip()
            return {"date_or_window": window, "event": event, "expected_impact": impact}
        return value


class ExpressionStrategy(BaseModel):
    structure: Literal["directional", "long_short_pair", "basket"]
    rationale: str
    hedge_rationale: str = ""


class ThesisChartSpec(BaseModel):
    title: str = ""
    formula: str = ""
    rebase: Optional[bool] = None
    note: str = ""


class SourceRef(BaseModel):
    id: str
    title: str
    author: str
    source_type: Literal["podcast", "letter", "post", "research"]
    date: str
    stance: Literal["supports", "refines", "challenges"]
    summary: str
    url: str = ""


class Thesis(BaseModel):
    slug: str  # folder name under data/theses/<slug>/
    title: str
    market: str  # e.g. "AI / Utilities", "Commodities", "US Rates"
    theme_tags: list[str]  # 2-4 tags used by Risk/PM for overlap detection
    status: Literal["candidate", "watching", "active", "validated", "invalidated", "closed"]
    stance: Literal["bull", "bear", "relative_value"]
    timeframe: str  # e.g. "6-12 months"
    core_thesis: str  # 2-3 crisp sentences
    contrarian_view: str  # Variant perception + strongest bear case
    red_team_summary: Optional[str] = None
    risk_pm_notes: Optional[str] = None
    positions: list[Position] = Field(default_factory=list)
    observables: list[Observable] = Field(default_factory=list)
    sources: list[SourceRef] = Field(default_factory=list)
    created_at: str
    updated_at: str
    close_note: Optional[str] = None
    ic_case_built: bool = False
    key_facts: list[KeyFact] = Field(default_factory=list)
    expression_strategy: Optional[ExpressionStrategy] = None
    thesis_chart: Optional[ThesisChartSpec] = None
    catalysts: list[Catalyst] = Field(default_factory=list)
    conviction: Literal["low", "medium", "high"] = "medium"
    visibility: Literal["private", "public"] = "private"
    forked_from: Optional[str] = None
    locked: bool = False


class ChangelogEntry(BaseModel):
    ts: str
    actor: Literal["cio", "analyst", "red_team", "risk_pm", "watchtower", "research", "chat"]
    action: str  # e.g. "merged_source", "red_team_run", "sized_position", "invalidation_broken"
    summary: str


class SuggestedObservable(BaseModel):
    kind: Literal["entry", "invalidation"] = "invalidation"
    description: str


def coerce_suggested_observables(value: object) -> list[dict[str, str]]:
    """Accept legacy string lists and structured entry/exit criteria."""
    if value is None:
        return []
    raw_items: list[object]
    if isinstance(value, str):
        raw_items = [value]
    elif isinstance(value, list):
        raw_items = value
    else:
        return []

    items: list[dict[str, str]] = []
    for item in raw_items:
        if isinstance(item, SuggestedObservable):
            items.append(item.model_dump())
            continue
        if isinstance(item, str):
            description = item.strip()
            if description:
                items.append({"kind": infer_observable_kind(description), "description": description})
            continue
        if isinstance(item, dict):
            description = str(
                item.get("description")
                or item.get("observable")
                or item.get("text")
                or item.get("criterion")
                or ""
            ).strip()
            if not description:
                continue
            kind_raw = str(item.get("kind") or item.get("type") or "").strip().lower()
            if kind_raw in {"entry", "enter"}:
                kind = "entry"
            elif kind_raw in {"invalidation", "exit", "invalidate", "invalidation_exit"}:
                kind = "invalidation"
            else:
                kind = infer_observable_kind(description)
            items.append({"kind": kind, "description": description})
    return items


def coerce_claim_tickers(value: object) -> list[dict[str, str]]:
    """Accept ticker strings or {ticker, direction} objects."""
    if value is None:
        return []
    raw_items: list[object]
    if isinstance(value, str):
        raw_items = [part.strip() for part in re.split(r"[,;/]", value) if part.strip()]
    elif isinstance(value, list):
        raw_items = value
    else:
        return []

    items: list[dict[str, str]] = []
    seen: set[str] = set()
    for item in raw_items:
        ticker = ""
        direction = "long"
        if isinstance(item, str):
            ticker = item.strip().upper()
        elif isinstance(item, dict):
            ticker = str(item.get("ticker") or item.get("symbol") or item.get("asset") or "").strip().upper()
            raw_direction = str(item.get("direction") or item.get("side") or item.get("stance") or "long").strip().lower()
            if raw_direction in {"short", "sell", "bear", "bearish"}:
                direction = "short"
        if not ticker or ticker in seen:
            continue
        seen.add(ticker)
        items.append({"ticker": ticker, "direction": direction})
    return items


def infer_observable_kind(description: str) -> str:
    lowered = description.strip().lower()
    if lowered.startswith("entry") or lowered.startswith("enter ") or " entry:" in f" {lowered}":
        return "entry"
    if any(token in lowered for token in ("exit", "invalidat", "stop out", "close the thesis")):
        return "invalidation"
    return "invalidation"


def normalize_theme_tags(value: object, *, limit: int = 6) -> list[str]:
    """Normalize tag strings to unique lowercase hyphen slugs."""
    raw: list[str] = []
    if isinstance(value, str) and value.strip():
        raw = [part.strip() for part in re.split(r"[,;/|]", value) if part.strip()]
    elif isinstance(value, list):
        raw = [str(item).strip() for item in value if str(item).strip()]

    tags: list[str] = []
    for item in raw:
        tag = re.sub(r"[^a-z0-9]+", "-", item.lower()).strip("-")
        if tag and tag not in tags:
            tags.append(tag)
        if len(tags) >= limit:
            break
    return tags


class ClaimTicker(BaseModel):
    ticker: str
    direction: Literal["long", "short"] = "long"


class InboxClaim(BaseModel):
    id: str
    source_title: str
    author: str
    source_type: Literal["podcast", "letter", "post", "research"]
    date: str
    url: str = ""
    market: str
    title: str
    core_thesis: str
    contrarian_view: str
    tickers: list[ClaimTicker] = Field(default_factory=list)
    timeframe: str
    suggested_observables: list[SuggestedObservable] = Field(default_factory=list)
    theme_tags: list[str] = Field(default_factory=list)
    # CIO chooses create vs merge; ingest no longer auto-matches running theses.
    relationship: Literal["reinforces", "refines", "challenges", "new"] = "new"
    target_thesis_slug: Optional[str] = None
    merge_rationale: str = ""
    proposed_diff_summary: str = ""
    triage_status: Literal["pending", "approved", "discarded"] = "pending"

    @field_validator("tickers", mode="before")
    @classmethod
    def _coerce_tickers(cls, value: object) -> object:
        return coerce_claim_tickers(value)

    @field_validator("suggested_observables", mode="before")
    @classmethod
    def _coerce_observables(cls, value: object) -> object:
        return coerce_suggested_observables(value)

    @field_validator("theme_tags", mode="before")
    @classmethod
    def _coerce_tags(cls, value: object) -> object:
        return normalize_theme_tags(value)


class AggregatedClaim(InboxClaim):
    """Inbox-shaped candidate produced by clustering related extracted theses."""

    source_claim_ids: list[str] = Field(default_factory=list)


class AggregationOverview(BaseModel):
    summary: str = ""
    clusters: list[str] = Field(default_factory=list)
    source_count: int = 0
    generated_at: str = ""


class AggregationBook(BaseModel):
    overview: Optional[AggregationOverview] = None
    claims: list[AggregatedClaim] = Field(default_factory=list)
    execution: Optional["ExecutionMeta"] = None


class AggregationEnvelope(BaseModel):
    overview: AggregationOverview = Field(default_factory=AggregationOverview)
    claims: list[AggregatedClaim] = Field(default_factory=list)


class PortfolioAllocation(BaseModel):
    thesis_slug: str
    size_pct: float  # % of total portfolio (0-100)


class Portfolio(BaseModel):
    """Personal sizing book. Stored separately from thesis research workspaces."""

    cash_pct: float
    allocations: list[PortfolioAllocation] = Field(default_factory=list)
    nav: float = Field(default=100_000.0, gt=0)  # book capital used to convert target % into shares
    updated_at: str


class PortfolioUpdate(BaseModel):
    nav: float = Field(gt=0)


class PriceBar(BaseModel):
    date: str
    close: float


class MarketHistory(BaseModel):
    ticker: str
    bars: list[PriceBar] = Field(default_factory=list)
    last_close: Optional[float] = None
    as_of: Optional[str] = None
    source: Literal["yfinance", "offline_fallback"] = "yfinance"
    error: Optional[str] = None


class SourceMeta(BaseModel):
    title: str
    author: str = "Unknown"
    source_type: Literal["podcast", "letter", "post", "research"] = "research"
    date: str
    url: str = ""


class IngestRequest(BaseModel):
    text: str
    meta: SourceMeta


class ClaimsEnvelope(BaseModel):
    claims: list[InboxClaim] = Field(default_factory=list)


class QualitativeCheck(BaseModel):
    status: Literal["holding", "weakening", "broken"]
    evidence: str


class ExecutionMeta(BaseModel):
    model: str
    latency_ms: int
    mode: Literal["live", "demo"]


class RedTeamReport(BaseModel):
    thesis_slug: str
    crowding_risks: str
    positioning_risks: str
    bear_case: str
    priced_in: str
    red_team_summary: str
    contrarian_view: str
    proposed_observables: list[Observable] = Field(default_factory=list)
    execution: Optional[ExecutionMeta] = None


class RiskPMReport(BaseModel):
    thesis_slug: str
    overlap_flags: list[str] = Field(default_factory=list)
    cash_pct: float
    recommended_size_pct_low: float
    recommended_size_pct_high: float
    trim_guidance: str
    risk_pm_notes: str
    execution: Optional[ExecutionMeta] = None


class WatchtowerReport(BaseModel):
    thesis_slug: str
    observables: list[Observable] = Field(default_factory=list)
    alert: bool = False
    alert_summary: str = ""
    execution: Optional[ExecutionMeta] = None


class CioAlert(BaseModel):
    thesis_slug: str
    thesis_title: str
    observable_id: str
    description: str
    evidence: str
    status: Literal["holding", "weakening", "broken", "triggered"]


class SizeRequest(BaseModel):
    positions: list[Position]


class ThesisPatch(BaseModel):
    title: Optional[str] = None
    core_thesis: Optional[str] = None
    contrarian_view: Optional[str] = None
    theme_tags: Optional[list[str]] = None
    observables: Optional[list[Observable]] = None
    positions: Optional[list[Position]] = None
    conviction: Optional[Literal["low", "medium", "high"]] = None
    visibility: Optional[Literal["private", "public"]] = None
    status: Optional[Literal["candidate", "watching", "active"]] = None

    @field_validator("theme_tags", mode="before")
    @classmethod
    def _coerce_tags(cls, value: object) -> object:
        if value is None:
            return None
        return normalize_theme_tags(value)


class CloseRequest(BaseModel):
    close_note: str
    status: Literal["validated", "invalidated", "closed"] = "closed"


class ResearchRequest(BaseModel):
    query: str


class ResearchMemo(BaseModel):
    title: str
    market: str
    core_thesis: str
    contrarian_view: str
    tickers: list[str] = Field(default_factory=list)
    timeframe: str
    theme_tags: list[str] = Field(default_factory=list)
    suggested_observables: list[str] = Field(default_factory=list)
    execution: Optional[ExecutionMeta] = None


class IngestResult(BaseModel):
    claims: list[InboxClaim] = Field(default_factory=list)
    execution: ExecutionMeta


class AggregationResult(BaseModel):
    book: AggregationBook
    execution: ExecutionMeta


class MergeAppendRequest(BaseModel):
    target_thesis_slug: str
    tickers: list[ClaimTicker] = Field(default_factory=list)
    observables: list[SuggestedObservable] = Field(default_factory=list)
    append_source: bool = True
    append_core_thesis: bool = True
    append_contrarian_view: bool = True

    @field_validator("tickers", mode="before")
    @classmethod
    def _coerce_tickers(cls, value: object) -> object:
        return coerce_claim_tickers(value)

    @field_validator("observables", mode="before")
    @classmethod
    def _coerce_observables(cls, value: object) -> object:
        return coerce_suggested_observables(value)


LLMProvider = Literal["openrouter", "openai", "anthropic", "gemini", "ollama"]
SearchProvider = Literal["duckduckgo", "tavily", "brave"]


class McpServerConfig(BaseModel):
    name: str
    url_or_command: str
    enabled: bool = False


class SearchResult(BaseModel):
    title: str
    url: str
    snippet: str


class TickerSnapshot(BaseModel):
    ticker: str
    price: Optional[float] = None
    return_6m_pct: Optional[float] = None
    high_52w: Optional[float] = None
    low_52w: Optional[float] = None
    market_cap: Optional[float] = None
    forward_pe: Optional[float] = None
    debt_to_equity: Optional[float] = None
    next_earnings_date: Optional[str] = None


class TickerFinancials(BaseModel):
    ticker: str
    market_cap: Optional[float] = None
    total_debt: Optional[float] = None
    total_cash: Optional[float] = None
    net_debt: Optional[float] = None
    ebitda: Optional[float] = None
    debt_to_equity: Optional[float] = None
    net_debt_to_ebitda: Optional[float] = None
    revenue_growth_pct: Optional[float] = None
    operating_margin_pct: Optional[float] = None
    free_cash_flow: Optional[float] = None
    error: Optional[str] = None


class PairStats(BaseModel):
    ticker: str
    benchmark: str
    correlation_6m: Optional[float] = None
    beta_6m: Optional[float] = None
    rel_return_6m_pct: Optional[float] = None


class DriverFormulaResult(BaseModel):
    formula: str
    kind: str = ""
    tokens: list[str] = Field(default_factory=list)
    last: Optional[float] = None
    return_6m_pct: Optional[float] = None
    last_values: dict[str, float] = Field(default_factory=dict)
    error: Optional[str] = None


class IcExpressionDraft(BaseModel):
    core_thesis: str
    key_facts: list[KeyFact] = Field(default_factory=list)
    expression_strategy: ExpressionStrategy
    positions: list[Position] = Field(default_factory=list)
    catalysts: list[Catalyst] = Field(default_factory=list)
    stance: Literal["bull", "bear", "relative_value"] = "bull"
    thesis_chart: Optional[ThesisChartSpec] = None

    @field_validator("expression_strategy", mode="before")
    @classmethod
    def _coerce_strategy(cls, value: object) -> object:
        if isinstance(value, str):
            return {"structure": "directional", "rationale": value.strip(), "hedge_rationale": ""}
        return value

    @field_validator("positions", mode="before")
    @classmethod
    def _coerce_positions(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        rows: list[object] = []
        for item in value:
            if isinstance(item, str) and item.strip():
                rows.append({"ticker": item.strip().upper(), "direction": "long", "role": ""})
            else:
                rows.append(item)
        return rows

    @field_validator("stance", mode="before")
    @classmethod
    def _coerce_stance(cls, value: object) -> object:
        raw = str(value or "bull").strip().lower().replace(" ", "_")
        if raw in {"bull", "long", "bullish"}:
            return "bull"
        if raw in {"bear", "short", "bearish"}:
            return "bear"
        if raw in {"relative_value", "relative", "pair", "long_short"}:
            return "relative_value"
        return value

    @field_validator("thesis_chart", mode="before")
    @classmethod
    def _coerce_thesis_chart(cls, value: object) -> object:
        if value is None or value == "":
            return None
        if isinstance(value, str):
            formula = value.strip()
            return {"title": formula, "formula": formula, "note": ""} if formula else None
        if isinstance(value, dict):
            formula = str(
                value.get("formula") or value.get("tickers") or value.get("series") or value.get("chart") or ""
            ).strip()
            if not formula:
                return None
            title = str(value.get("title") or formula).strip()
            note = str(value.get("note") or value.get("rationale") or "").strip()
            return {
                "title": title,
                "formula": formula,
                "rebase": value.get("rebase"),
                "note": note,
            }
        return value


class IcRiskDraft(BaseModel):
    contrarian_view: str
    observables: list[Observable] = Field(default_factory=list)

    @field_validator("observables", mode="before")
    @classmethod
    def _coerce_observables(cls, value: object) -> object:
        if not isinstance(value, list):
            return value
        rows: list[object] = []
        for index, item in enumerate(value):
            if isinstance(item, str) and item.strip():
                description = item.strip()
                rows.append(
                    {
                        "id": f"ic-obs-{index + 1}",
                        "kind": infer_observable_kind(description),
                        "description": description,
                        "rule_type": "qualitative",
                    }
                )
            elif isinstance(item, dict):
                description = str(item.get("description") or item.get("text") or item.get("observable") or "").strip()
                kind = item.get("kind") or infer_observable_kind(description)
                rows.append(
                    {
                        **item,
                        "id": str(item.get("id") or f"ic-obs-{index + 1}"),
                        "kind": kind,
                        "description": description or str(item.get("description") or ""),
                        "rule_type": item.get("rule_type") or "qualitative",
                    }
                )
            else:
                rows.append(item)
        return rows


class ThesisDraftRequest(BaseModel):
    title: str
    market: str = "General"
    core_thesis: str
    contrarian_view: str = ""
    tickers: list[str] = Field(default_factory=list)
    timeframe: str = "6-12 months"
    theme_tags: list[str] = Field(default_factory=list)
    stance: Literal["bull", "bear", "relative_value"] = "bull"

    @field_validator("theme_tags", mode="before")
    @classmethod
    def _coerce_tags(cls, value: object) -> object:
        return normalize_theme_tags(value)

    @field_validator("tickers", mode="before")
    @classmethod
    def _coerce_tickers(cls, value: object) -> object:
        if isinstance(value, str):
            return [part.strip().upper() for part in re.split(r"[,;\s]+", value) if part.strip()]
        if isinstance(value, list):
            return [str(item).strip().upper() for item in value if str(item).strip()]
        return []


class ChartPoint(BaseModel):
    date: str
    value: float


class ChartSeries(BaseModel):
    ticker: str
    label: str
    points: list[ChartPoint] = Field(default_factory=list)
    last: Optional[float] = None


class MacroContextChart(BaseModel):
    kind: Literal["macro", "relative_strength", "thesis"]
    title: str
    series: list[ChartSeries] = Field(default_factory=list)
    threshold: Optional[float] = None
    threshold_label: str = ""
    note: str = ""


class RangeGauge(BaseModel):
    ticker: str
    low_52w: Optional[float] = None
    high_52w: Optional[float] = None
    price: Optional[float] = None


class ThesisCharts(BaseModel):
    legs: list[ChartSeries] = Field(default_factory=list)
    context: Optional[MacroContextChart] = None
    ranges: list[RangeGauge] = Field(default_factory=list)


class AppSettings(BaseModel):
    provider: LLMProvider = "openrouter"
    api_key: str = ""
    model: str = "openrouter/anthropic/claude-sonnet-4"
    base_url: str = ""
    search_provider: SearchProvider = "duckduckgo"
    search_api_key: str = ""
    mcp_servers: list[McpServerConfig] = Field(default_factory=list)


class SettingsPublic(BaseModel):
    provider: LLMProvider
    api_key_masked: str
    api_key_set: bool
    model: str
    base_url: str
    mode: Literal["live", "demo"]
    live_label: str
    search_provider: SearchProvider = "duckduckgo"
    search_api_key_masked: str = ""
    search_api_key_set: bool = False
    mcp_servers: list[McpServerConfig] = Field(default_factory=list)


class SettingsUpdate(BaseModel):
    provider: LLMProvider
    api_key: Optional[str] = None
    model: str
    base_url: str = ""
    search_provider: Optional[SearchProvider] = None
    search_api_key: Optional[str] = None
    mcp_servers: Optional[list[McpServerConfig]] = None


class SettingsTestResult(BaseModel):
    ok: bool
    latency_ms: int
    model: str
    error: Optional[str] = None


class PortfolioTickerRow(BaseModel):
    ticker: str
    thesis_slug: str
    thesis_title: str
    side: Literal["long", "short"]
    size_pct: float
    entry_price: Optional[float] = None
    live_price: Optional[float] = None
    pnl_pct: Optional[float] = None
    invalidation_price: Optional[float] = None
    distance_pct: Optional[float] = None
    status: Literal["intact", "weakening", "broken"]
    price_source: Literal["yfinance", "offline_fallback", "cache"] = "yfinance"
    as_of: Optional[str] = None


class TagExposure(BaseModel):
    tag: str
    allocation_pct: float
    long_pct: float
    short_pct: float
    delta_pct: float


class CategoryExposure(BaseModel):
    category: AssetCategory
    allocation_pct: float
    long_pct: float
    short_pct: float
    delta_pct: float


class PortfolioLive(BaseModel):
    cash_pct: float
    allocated_pct: float
    active_theses: int
    overlap_warnings: list[str] = Field(default_factory=list)
    tag_exposures: list[TagExposure] = Field(default_factory=list)
    category_exposures: list[CategoryExposure] = Field(default_factory=list)
    rows: list[PortfolioTickerRow] = Field(default_factory=list)
    refreshed_at: str


RoutineInterval = Literal["15m", "1h", "6h", "daily"]
RoutineKind = Literal["price_watchtower", "full_watchtower"]


class Routine(BaseModel):
    id: str
    name: str
    kind: RoutineKind
    enabled: bool
    interval: RoutineInterval
    last_run_at: Optional[str] = None
    last_status: Optional[Literal["ok", "error"]] = None


class RoutineUpdate(BaseModel):
    enabled: Optional[bool] = None
    interval: Optional[RoutineInterval] = None


class ObservableChange(BaseModel):
    thesis_slug: str
    observable_id: str
    description: str
    previous_status: str
    new_status: str


class RoutineRun(BaseModel):
    id: str
    routine_id: str
    routine_name: str
    started_at: str
    finished_at: str
    status: Literal["ok", "error"]
    theses_checked: list[str] = Field(default_factory=list)
    changes: list[ObservableChange] = Field(default_factory=list)
    error: Optional[str] = None
    summary: str = ""


class RoutinesFile(BaseModel):
    routines: list[Routine] = Field(default_factory=list)
    history: list[RoutineRun] = Field(default_factory=list)


Conviction = Literal["low", "medium", "high"]
SizingMode = Literal["inverse_vol", "scale_current"]


class RiskPositionRow(BaseModel):
    ticker: str
    thesis_slug: str
    thesis_title: str
    conviction: Conviction
    side: Literal["long", "short"]
    current_size_pct: float
    signed_weight: float
    ann_vol_pct: float
    risk_share_pct: float
    recommended_size_pct: float
    delta_pct: float
    live_price: Optional[float] = None
    pnl_pct: Optional[float] = None
    status: Literal["intact", "weakening", "broken"] = "intact"
    recommended_risk_share_pct: float = 0.0


class ThesisRiskRow(BaseModel):
    thesis_slug: str
    thesis_title: str
    conviction: Conviction
    capital_weight_pct: float
    risk_share_pct: float
    thesis_vol_pct: float
    status: Literal["intact", "weakening", "broken"] = "intact"
    last_checked: Optional[str] = None
    observables_total: int = 0
    observables_broken: int = 0
    pnl_pct: Optional[float] = None
    recommended_capital_weight_pct: float = 0.0
    recommended_risk_share_pct: float = 0.0


class CorrelationMatrix(BaseModel):
    tickers: list[str] = Field(default_factory=list)
    values: list[list[float]] = Field(default_factory=list)


class HighCorrPair(BaseModel):
    ticker_a: str
    ticker_b: str
    correlation: float


class ThesisCorrelationMatrix(BaseModel):
    slugs: list[str] = Field(default_factory=list)
    titles: list[str] = Field(default_factory=list)
    values: list[list[float]] = Field(default_factory=list)


class ThesisCorrPair(BaseModel):
    slug_a: str
    slug_b: str
    title_a: str
    title_b: str
    correlation: float


class StressTestResult(BaseModel):
    name: str
    shock: str
    benchmark: str
    beta: Optional[float] = None
    estimated_pnl_pct: Optional[float] = None


class ApplySizingRequest(BaseModel):
    target_vol_pct: float = 12.0
    mode: SizingMode = "inverse_vol"
    max_gross_pct: float = 100.0
    max_single_pos_pct: float = 25.0


class PortfolioRiskReport(BaseModel):
    portfolio_vol_pct: float
    target_vol_pct: float
    achievable_vol_pct: float
    capped: bool
    gross_exposure_pct: float
    net_exposure_pct: float
    cash_pct: float
    projected_vol_pct: float
    new_cash_pct: float
    mode: SizingMode
    max_gross_pct: float
    max_single_pos_pct: float
    positions: list[RiskPositionRow] = Field(default_factory=list)
    theses: list[ThesisRiskRow] = Field(default_factory=list)
    correlation_matrix: CorrelationMatrix = Field(default_factory=CorrelationMatrix)
    high_corr_pairs: list[HighCorrPair] = Field(default_factory=list)
    thesis_correlation_matrix: ThesisCorrelationMatrix = Field(default_factory=ThesisCorrelationMatrix)
    thesis_corr_pairs: list[ThesisCorrPair] = Field(default_factory=list)
    stress_tests: list[StressTestResult] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PublicThesisDossier(BaseModel):
    thesis: Thesis
    charts: ThesisCharts
    changelog: list[ChangelogEntry] = Field(default_factory=list)
    thesis_vol_pct: Optional[float] = None
    last_checked: Optional[str] = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[ChatMessage] = Field(default_factory=list)


class ChatToolCall(BaseModel):
    tool: str
    query_or_args: str
    summary: str


class ChatResponse(BaseModel):
    reply: str
    tool_calls: list[ChatToolCall] = Field(default_factory=list)
    mode: Literal["live", "demo"]
    model: str


class ChatInsightRequest(BaseModel):
    summary: str


class CopilotChatRequest(BaseModel):
    message: str
    history: list[ChatMessage] = Field(default_factory=list)
    context_type: Literal["global", "thesis", "portfolio"] = "global"
    context_id: Optional[str] = None


class CopilotToolTrace(BaseModel):
    step: int
    tool: str
    args_summary: str
    result_summary: str


class CopilotCreateThesisDraft(BaseModel):
    title: str
    market: str = "General"
    category: str = ""
    core_thesis: str
    contrarian_view: str = ""
    stance: Literal["bull", "bear", "relative_value"] = "bull"
    timeframe: str = "6-12 months"
    theme_tags: list[str] = Field(default_factory=list)
    positions: list[Position] = Field(default_factory=list)
    thesis_chart: Optional[ThesisChartSpec] = None
    observables: list[Observable] = Field(default_factory=list)
    expression_strategy: Optional[ExpressionStrategy] = None

    @field_validator("theme_tags", mode="before")
    @classmethod
    def _coerce_tags(cls, value: object) -> object:
        return normalize_theme_tags(value)

    @model_validator(mode="before")
    @classmethod
    def _category_as_market(cls, value: object) -> object:
        if not isinstance(value, dict):
            return value
        market = str(value.get("market") or "").strip()
        category = str(value.get("category") or "").strip()
        if not market and category:
            return {**value, "market": category}
        if market and not category:
            return {**value, "category": market}
        return value


class CopilotUpdateThesisDraft(BaseModel):
    slug: str = ""
    title: Optional[str] = None
    core_thesis: Optional[str] = None
    contrarian_view: Optional[str] = None
    positions: Optional[list[Position]] = None
    add_positions: list[Position] = Field(default_factory=list)
    thesis_chart: Optional[ThesisChartSpec] = None
    add_observables: list[Observable] = Field(default_factory=list)
    observables: Optional[list[Observable]] = None
    theme_tags: Optional[list[str]] = None

    @field_validator("theme_tags", mode="before")
    @classmethod
    def _coerce_tags(cls, value: object) -> object:
        if value is None:
            return None
        return normalize_theme_tags(value)


class CopilotResearchNoteDraft(BaseModel):
    slug: str = ""
    title: str = "Copilot research note"
    summary: str
    tickers: list[str] = Field(default_factory=list)
    url: str = ""


class CopilotProposal(BaseModel):
    id: str
    kind: Literal["create_thesis", "update_thesis", "save_research_note"]
    title: str
    summary: str
    create_thesis: Optional[CopilotCreateThesisDraft] = None
    update_thesis: Optional[CopilotUpdateThesisDraft] = None
    save_research_note: Optional[CopilotResearchNoteDraft] = None


class CopilotChatResponse(BaseModel):
    reply: str
    tool_trace: list[CopilotToolTrace] = Field(default_factory=list)
    proposals: list[CopilotProposal] = Field(default_factory=list)
    mode: Literal["live", "demo"]
    model: str


class CopilotApplyRequest(BaseModel):
    proposal: CopilotProposal


class CopilotApplyResponse(BaseModel):
    thesis: Thesis
    proposal_id: str
    kind: Literal["create_thesis", "update_thesis", "save_research_note"]


class Profile(BaseModel):
    user_id: str
    handle: str
    display_name: str = ""
    portfolio_public: bool = False
    free_runs_used: int = 0
    free_runs_limit: int = 10
    settings: dict[str, object] = Field(default_factory=dict)
    created_at: str = ""


class ProfileUpdate(BaseModel):
    handle: Optional[str] = None
    display_name: Optional[str] = None
    portfolio_public: Optional[bool] = None


class MeResponse(BaseModel):
    hosted_mode: bool
    user: Optional[Profile] = None
    email: str = ""
    free_runs_used: int = 0
    free_runs_limit: int = 10


class PublicPortfolioPage(BaseModel):
    handle: str
    display_name: str
    portfolio: Portfolio
    theses: list[Thesis] = Field(default_factory=list)
    risk: Optional[PortfolioRiskReport] = None
    changelog: list[ChangelogEntry] = Field(default_factory=list)


class PublicThesisCard(BaseModel):
    slug: str
    title: str
    market: str
    stance: Literal["bull", "bear", "relative_value"]
    status: Literal["candidate", "watching", "active", "validated", "invalidated", "closed"]
    theme_tags: list[str] = Field(default_factory=list)
    core_thesis: str
    updated_at: str
    handle: str
    display_name: str


class Workspace(BaseModel):
    slug: str
    title: str
    created_at: str
    updated_at: str
    is_default: bool = False


class WorkspaceCreate(BaseModel):
    title: str


class WorkspaceDetail(BaseModel):
    workspace: Workspace
    messages: list[ChatMessage] = Field(default_factory=list)


class WorkspaceChatRequest(BaseModel):
    message: str


class WorkspaceChatResponse(BaseModel):
    messages: list[ChatMessage]
    reply: str
    mode: Literal["live", "demo"]
    model: str


class ThesisDeleteResponse(BaseModel):
    slug: str
    deleted: bool = True


class AgentTool(BaseModel):
    name: str
    description: str
    source: Literal["builtin", "python", "mcp"] = "builtin"


class AgentCard(BaseModel):
    id: str
    name: str
    role: str
    prompt: str
    tools: list[AgentTool] = Field(default_factory=list)


AggregationBook.model_rebuild()
