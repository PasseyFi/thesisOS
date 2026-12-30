"""Portfolio, alerts, live ticker rows, and market-data routes."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, Query

from backend.market_data import get_price_history, history_is_cached, prefetch_price_histories
from backend.tools.market_data import _CHART_LOOKBACK_DAYS
from backend.models import (
    ApplySizingRequest,
    ChangelogEntry,
    CioAlert,
    MarketHistory,
    CategoryExposure,
    Portfolio,
    PortfolioAllocation,
    PortfolioLive,
    PortfolioUpdate,
    PortfolioRiskReport,
    PortfolioTickerRow,
    SizingMode,
    TagExposure,
    Thesis,
)
from backend.risk_engine import MACRO_BENCHMARKS, apply_sizing_request, compute_portfolio_risk
from backend.storage import (
    StorageError,
    append_changelog,
    list_theses,
    load_portfolio,
    save_portfolio,
    save_thesis,
)

router = APIRouter(prefix="/api", tags=["portfolio"])

_OPEN_STATUSES = {"active", "watching", "candidate"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _thesis_status(thesis: Thesis) -> str:
    if any(item.kind == "invalidation" and item.status == "broken" for item in thesis.observables):
        return "broken"
    if any(item.status == "weakening" for item in thesis.observables):
        return "weakening"
    return "intact"


def _pnl_pct(side: str, entry: float | None, live: float | None) -> float | None:
    if entry is None or live is None or entry == 0:
        return None
    raw = ((live - entry) / entry) * 100.0
    return round(-raw if side == "short" else raw, 2)


def _distance_pct(side: str, live: float | None, invalidation: float | None) -> float | None:
    if live is None or invalidation is None or live == 0:
        return None
    if side == "short":
        return round(((invalidation - live) / live) * 100.0, 2)
    return round(((live - invalidation) / live) * 100.0, 2)


def tag_exposures(theses: list[Thesis]) -> list[TagExposure]:
    """Gross and net tag exposure. A thesis contributes its full size to every tag."""
    long_pct: dict[str, float] = {}
    short_pct: dict[str, float] = {}
    for thesis in theses:
        if thesis.status not in _OPEN_STATUSES:
            continue
        tags = thesis.theme_tags
        if not tags:
            continue
        for position in thesis.positions:
            size = position.size_pct
            if size <= 0:
                continue
            bucket = short_pct if position.direction == "short" else long_pct
            for tag in tags:
                bucket[tag] = bucket.get(tag, 0.0) + size

    tags = sorted(set(long_pct) | set(short_pct))
    rows: list[TagExposure] = []
    for tag in tags:
        long_value = round(long_pct.get(tag, 0.0), 4)
        short_value = round(short_pct.get(tag, 0.0), 4)
        rows.append(
            TagExposure(
                tag=tag,
                allocation_pct=round(long_value + short_value, 4),
                long_pct=long_value,
                short_pct=short_value,
                delta_pct=round(long_value - short_value, 4),
            )
        )
    rows.sort(key=lambda row: (-row.allocation_pct, row.tag))
    return rows


def category_exposures(theses: list[Thesis]) -> list[CategoryExposure]:
    """Gross and net exposure by ticker category. Each position belongs to one category."""
    long_pct: dict[str, float] = {}
    short_pct: dict[str, float] = {}
    for thesis in theses:
        if thesis.status not in _OPEN_STATUSES:
            continue
        for position in thesis.positions:
            size = position.size_pct
            if size <= 0:
                continue
            bucket = short_pct if position.direction == "short" else long_pct
            bucket[position.category] = bucket.get(position.category, 0.0) + size

    order = ("stock", "metals", "bonds", "misc")
    rows: list[CategoryExposure] = []
    for category in order:
        long_value = round(long_pct.get(category, 0.0), 4)
        short_value = round(short_pct.get(category, 0.0), 4)
        if long_value == 0 and short_value == 0:
            continue
        rows.append(
            CategoryExposure(
                category=category,  # type: ignore[arg-type]
                allocation_pct=round(long_value + short_value, 4),
                long_pct=long_value,
                short_pct=short_value,
                delta_pct=round(long_value - short_value, 4),
            )
        )
    return rows


def _overlap_warnings(theses: list[Thesis], portfolio: Portfolio) -> list[str]:
    del portfolio
    warnings = [
        f"{row.allocation_pct:.1f}% of the book is concentrated in {row.tag}."
        for row in tag_exposures(theses)
        if row.allocation_pct > 35.0
    ]
    return warnings


@router.get("/portfolio", response_model=Portfolio)
def get_portfolio() -> Portfolio:
    try:
        return load_portfolio()
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.patch("/portfolio", response_model=Portfolio)
def patch_portfolio(payload: PortfolioUpdate) -> Portfolio:
    try:
        portfolio = load_portfolio()
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    updated = portfolio.model_copy(update={"nav": round(payload.nav, 2), "updated_at": _now()})
    save_portfolio(updated)
    return updated


def _risk_report(
    *,
    target_vol: float,
    mode: SizingMode,
    max_gross: float,
    max_single: float,
) -> PortfolioRiskReport:
    try:
        portfolio = load_portfolio()
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    request = apply_sizing_request(
        ApplySizingRequest(
            target_vol_pct=target_vol,
            mode=mode,
            max_gross_pct=max_gross,
            max_single_pos_pct=max_single,
        )
    )
    return compute_portfolio_risk(
        list_theses(),
        portfolio,
        target_vol_pct=request.target_vol_pct,
        mode=request.mode,
        max_gross_pct=request.max_gross_pct,
        max_single_pos_pct=request.max_single_pos_pct,
    )


@router.get("/portfolio/risk", response_model=PortfolioRiskReport)
def get_portfolio_risk(
    target_vol: float = Query(default=12.0, ge=1.0, le=50.0),
    mode: SizingMode = Query(default="inverse_vol"),
    max_gross: float = Query(default=100.0, ge=1.0, le=150.0),
    max_single: float = Query(default=25.0, ge=1.0, le=100.0),
) -> PortfolioRiskReport:
    return _risk_report(target_vol=target_vol, mode=mode, max_gross=max_gross, max_single=max_single)


@router.post("/portfolio/apply-sizing", response_model=PortfolioRiskReport)
def apply_portfolio_sizing(payload: ApplySizingRequest) -> PortfolioRiskReport:
    request = apply_sizing_request(payload)
    report = _risk_report(
        target_vol=request.target_vol_pct,
        mode=request.mode,
        max_gross=request.max_gross_pct,
        max_single=request.max_single_pos_pct,
    )
    now = _now()
    by_key = {(row.thesis_slug, row.ticker): row for row in report.positions}
    modified: list[Thesis] = []
    for thesis in list_theses():
        changed = False
        positions = []
        for position in thesis.positions:
            row = by_key.get((thesis.slug, position.ticker.upper()))
            if row is None:
                positions.append(position)
                continue
            next_size = round(row.recommended_size_pct, 4)
            if abs(next_size - position.size_pct) > 1e-6:
                changed = True
            positions.append(position.model_copy(update={"size_pct": next_size}))
        if not changed:
            continue
        updated = thesis.model_copy(update={"positions": positions, "updated_at": now})
        save_thesis(updated)
        modified.append(updated)
        append_changelog(
            thesis.slug,
            ChangelogEntry(
                ts=now,
                actor="cio",
                action="vol_target_rebalance",
                summary=(
                    f"CIO applied {request.mode} vol-target sizing at {request.target_vol_pct:.1f}% "
                    f"target vol (gross cap {request.max_gross_pct:.0f}%)."
                ),
            ),
        )

    theses = list_theses()
    allocations: list[PortfolioAllocation] = []
    for thesis in theses:
        if thesis.status not in _OPEN_STATUSES:
            continue
        size = round(sum(position.size_pct for position in thesis.positions), 4)
        if size > 0:
            allocations.append(PortfolioAllocation(thesis_slug=thesis.slug, size_pct=size))
    invested = round(sum(row.size_pct for row in allocations), 4)
    if invested > request.max_gross_pct + 0.0001:
        raise HTTPException(status_code=400, detail="Recommended gross exposure exceeds the cap")
    try:
        portfolio = load_portfolio()
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    save_portfolio(
        portfolio.model_copy(
            update={
                "cash_pct": round(100.0 - invested, 4),
                "allocations": allocations,
                "updated_at": now,
            }
        )
    )
    del modified
    return _risk_report(
        target_vol=request.target_vol_pct,
        mode=request.mode,
        max_gross=request.max_gross_pct,
        max_single=request.max_single_pos_pct,
    )


@router.get("/portfolio/live", response_model=PortfolioLive)
def get_portfolio_live(refresh: bool = Query(default=False)) -> PortfolioLive:
    try:
        portfolio = load_portfolio()
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    theses = list_theses()
    open_theses = [thesis for thesis in theses if thesis.status in _OPEN_STATUSES]
    live_tickers = [position.ticker for thesis in open_theses for position in thesis.positions]
    cached_before = {
        ticker.strip().upper(): (not refresh) and history_is_cached(ticker)
        for ticker in live_tickers
        if ticker.strip()
    }
    prefetch_price_histories([*live_tickers, *MACRO_BENCHMARKS], force=refresh)
    rows: list[PortfolioTickerRow] = []
    for thesis in open_theses:
        status = _thesis_status(thesis)
        for position in thesis.positions:
            history = get_price_history(position.ticker)
            from_cache = cached_before.get(position.ticker.strip().upper(), False)
            live_price = history.last_close
            source = "cache" if from_cache else history.source
            rows.append(
                PortfolioTickerRow(
                    ticker=position.ticker.upper(),
                    thesis_slug=thesis.slug,
                    thesis_title=thesis.title,
                    side=position.direction,
                    size_pct=position.size_pct,
                    entry_price=position.entry_price,
                    live_price=live_price,
                    pnl_pct=_pnl_pct(position.direction, position.entry_price, live_price),
                    invalidation_price=position.invalidation_price,
                    distance_pct=_distance_pct(position.direction, live_price, position.invalidation_price),
                    status=status,  # type: ignore[arg-type]
                    price_source=source,  # type: ignore[arg-type]
                    as_of=history.as_of,
                )
            )

    allocated = round(sum(row.size_pct for row in portfolio.allocations), 4)
    return PortfolioLive(
        cash_pct=portfolio.cash_pct,
        allocated_pct=allocated,
        active_theses=sum(1 for thesis in theses if thesis.status == "active"),
        overlap_warnings=_overlap_warnings(theses, portfolio),
        tag_exposures=tag_exposures(theses),
        category_exposures=category_exposures(theses),
        rows=rows,
        refreshed_at=_now(),
    )


@router.get("/alerts", response_model=list[CioAlert])
def get_alerts() -> list[CioAlert]:
    alerts: list[CioAlert] = []
    for thesis in list_theses():
        if thesis.status not in _OPEN_STATUSES:
            continue
        for observable in thesis.observables:
            if observable.kind == "invalidation" and observable.status == "broken":
                alerts.append(
                    CioAlert(
                        thesis_slug=thesis.slug,
                        thesis_title=thesis.title,
                        observable_id=observable.id,
                        description=observable.description,
                        evidence=observable.evidence,
                        status=observable.status,
                    )
                )
    return alerts


@router.get("/market/{ticker}", response_model=MarketHistory)
def get_market(ticker: str) -> MarketHistory:
    return get_price_history(ticker, lookback_days=_CHART_LOOKBACK_DAYS)
