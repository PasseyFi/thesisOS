"""yfinance wrapper, macro aliases, snapshots, pair stats, and price rules.

The Observables agent must evaluate ``rule_type == "price_rule"`` observables here.
Raw OHLCV candles are never sent to an LLM.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional

from backend.models import (
    ChartPoint,
    ChartSeries,
    MacroContextChart,
    MarketHistory,
    Observable,
    DriverFormulaResult,
    PairStats,
    PriceBar,
    RangeGauge,
    Thesis,
    ThesisChartSpec,
    ThesisCharts,
    TickerFinancials,
    TickerSnapshot,
)

_LOOKBACK_DAYS = 183  # ~6 months of calendar days, used by snapshots and pair stats
_CHART_LOOKBACK_DAYS = 366  # ~12 months of calendar days for plotted series
_YEAR_LOOKBACK_DAYS = 370
_QUOTE_TTL_SEC = 60
_DOWNLOAD_LOOKBACK_DAYS = _YEAR_LOOKBACK_DAYS
_QUOTE_CACHE: dict[str, tuple[float, MarketHistory]] = {}

MACRO_ALIASES: dict[str, str] = {
    "US10Y": "^TNX",
    "US2Y": "^IRX",
    "DXY": "DX-Y.NYB",
    "WTI": "CL=F",
    "BRENT": "BZ=F",
    "GOLD": "GC=F",
    "COPPER": "HG=F",
    "VIX": "^VIX",
}


def resolve_symbol(ticker: str) -> str:
    """Map a display ticker or macro alias onto the yfinance symbol."""
    raw = ticker.strip()
    if not raw:
        return ""
    alias = MACRO_ALIASES.get(raw.upper())
    if alias:
        return alias
    return raw.upper()


def display_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def _today() -> date:
    return datetime.now(timezone.utc).date()


def _offline_history(ticker: str, error: str, lookback_days: int = _LOOKBACK_DAYS) -> MarketHistory:
    """Deterministic synthetic daily closes so the UI never crashes offline."""
    seed = sum(ord(ch) for ch in ticker.upper()) or 1
    last = 40.0 + (seed % 280)
    bars: list[PriceBar] = []
    cursor = _today() - timedelta(days=lookback_days)
    price = last * 0.92
    while cursor <= _today():
        if cursor.weekday() < 5:
            drift = ((seed * (cursor.toordinal() % 17)) % 11) - 5
            price = max(1.0, price + drift * 0.15)
            bars.append(PriceBar(date=cursor.isoformat(), close=round(price, 2)))
        cursor += timedelta(days=1)
    last_close = bars[-1].close if bars else None
    as_of = bars[-1].date if bars else None
    return MarketHistory(
        ticker=ticker.upper(),
        bars=bars,
        last_close=last_close,
        as_of=as_of,
        source="offline_fallback",
        error=error,
    )


def clear_quote_cache() -> None:
    _QUOTE_CACHE.clear()


def _fresh_cached_history(ticker: str) -> Optional[MarketHistory]:
    cached = _QUOTE_CACHE.get(ticker)
    if cached and time.time() - cached[0] < _QUOTE_TTL_SEC:
        return cached[1]
    return None


def _store_history(ticker: str, history: MarketHistory) -> None:
    _QUOTE_CACHE[ticker] = (time.time(), history)


def _slice_history(history: MarketHistory, lookback_days: int) -> MarketHistory:
    if not history.bars:
        return history
    cutoff = (_today() - timedelta(days=max(1, lookback_days))).isoformat()
    bars = [bar for bar in history.bars if bar.date >= cutoff]
    if not bars:
        bars = history.bars[-1:]
    return history.model_copy(
        update={
            "bars": bars,
            "last_close": bars[-1].close,
            "as_of": bars[-1].date,
        }
    )


def _close_series(frame: object) -> object:
    close_col = "Close"
    columns = getattr(frame, "columns", None)
    if columns is None:
        return None
    if close_col not in columns:
        if hasattr(columns, "get_level_values"):
            close_candidates = [
                col for col in columns if (col[0] if isinstance(col, tuple) else col) == "Close"
            ]
            if not close_candidates:
                return None
            return frame[close_candidates[0]]  # type: ignore[index]
        return None
    series = frame[close_col]  # type: ignore[index]
    if hasattr(series, "columns"):
        series = series.iloc[:, 0]
    return series


def _closes_for_symbol(frame: object, symbol: str) -> object:
    columns = getattr(frame, "columns", None)
    if columns is None:
        return None
    nlevels = getattr(columns, "nlevels", 1)
    if nlevels and nlevels > 1:
        wanted = symbol.upper()
        for col in columns:
            if not isinstance(col, tuple) or len(col) < 2:
                continue
            left = str(col[0])
            right = str(col[1])
            if left == "Close" and right.upper() == wanted:
                return frame[col]  # type: ignore[index]
            if right == "Close" and left.upper() == wanted:
                return frame[col]  # type: ignore[index]
        return None
    return _close_series(frame)


def _history_from_series(ticker: str, series: object, lookback_days: int, error: str) -> MarketHistory:
    if series is None:
        return _offline_history(ticker, error, lookback_days)
    bars: list[PriceBar] = []
    items = series.items() if hasattr(series, "items") else []
    for idx, value in items:
        if value is None:
            continue
        try:
            close = float(value)
        except (TypeError, ValueError):
            continue
        if close != close:  # NaN
            continue
        if hasattr(idx, "date"):
            bar_date = idx.date().isoformat()
        else:
            bar_date = str(idx)[:10]
        bars.append(PriceBar(date=bar_date, close=round(close, 4)))
    if not bars:
        return _offline_history(ticker, "yfinance returned no usable closes", lookback_days)
    return MarketHistory(
        ticker=ticker,
        bars=bars,
        last_close=bars[-1].close,
        as_of=bars[-1].date,
        source="yfinance",
        error=None,
    )


def _unique_tickers(tickers: Iterable[str]) -> list[str]:
    found: list[str] = []
    for raw in tickers:
        ticker = display_ticker(raw)
        if ticker and ticker not in found:
            found.append(ticker)
    return found


def prefetch_price_histories(
    tickers: Iterable[str],
    lookback_days: int = _LOOKBACK_DAYS,
    *,
    force: bool = False,
) -> dict[str, MarketHistory]:
    """Download missing tickers in one yfinance call and return sliced histories."""
    requested = _unique_tickers(tickers)
    missing = [ticker for ticker in requested if force or _fresh_cached_history(ticker) is None]
    if missing:
        _download_histories(missing, force=force)
    result: dict[str, MarketHistory] = {}
    for ticker in requested:
        cached = _fresh_cached_history(ticker)
        history = cached if cached is not None else _offline_history(ticker, "yfinance returned no rows")
        result[ticker] = _slice_history(history, lookback_days)
    return result


def _download_histories(display_tickers: list[str], *, force: bool = False) -> None:
    pending = [ticker for ticker in display_tickers if force or _fresh_cached_history(ticker) is None]
    if not pending:
        return

    resolved: dict[str, list[str]] = {}
    for ticker in pending:
        resolved.setdefault(resolve_symbol(ticker), []).append(ticker)
    symbols = list(resolved)
    download_lookback = _DOWNLOAD_LOOKBACK_DAYS

    def _store_offline(error: str) -> None:
        for ticker in pending:
            _store_history(ticker, _offline_history(ticker, error, download_lookback))

    try:
        import yfinance as yf

        end = _today() + timedelta(days=1)
        start = _today() - timedelta(days=download_lookback)
        frame = yf.download(
            symbols,
            start=start.isoformat(),
            end=end.isoformat(),
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=True,
        )
        if frame is None or getattr(frame, "empty", True):
            _store_offline("yfinance returned no rows")
            return
        for symbol, tickers in resolved.items():
            series = _closes_for_symbol(frame, symbol)
            for ticker in tickers:
                history = _history_from_series(
                    ticker,
                    series,
                    download_lookback,
                    "yfinance frame missing Close column",
                )
                _store_history(ticker, history)
    except Exception as exc:  # noqa: BLE001 — market data must never crash the API
        _store_offline(f"yfinance error: {exc}")


def history_is_cached(ticker: str) -> bool:
    symbol = display_ticker(ticker)
    return bool(symbol) and _fresh_cached_history(symbol) is not None


def get_cached_history(ticker: str, *, force: bool = False) -> tuple[MarketHistory, bool]:
    """Return price history, using a 60s in-memory cache unless ``force`` is set."""
    symbol = display_ticker(ticker)
    cached_hit = (not force) and history_is_cached(symbol)
    history = get_price_history(symbol, force=force)
    return history, cached_hit


def get_price_history(
    ticker: str,
    lookback_days: int = _LOOKBACK_DAYS,
    *,
    force: bool = False,
) -> MarketHistory:
    """Return daily closes for the requested window. Never raises on network or empty data."""
    requested = display_ticker(ticker)
    if not requested:
        return _offline_history("UNKNOWN", "Ticker is empty", lookback_days)
    cached = None if force else _fresh_cached_history(requested)
    if cached is None:
        prefetch_price_histories([requested], lookback_days=lookback_days, force=force)
        cached = _fresh_cached_history(requested)
    if cached is None:
        return _offline_history(requested, "yfinance returned no rows", lookback_days)
    return _slice_history(cached, lookback_days)


def _window_closes(history: MarketHistory, days: int) -> list[float]:
    window = max(1, days)
    return [bar.close for bar in history.bars[-window:]]


def _finite(value: object) -> Optional[float]:
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    if number != number:
        return None
    return number


def _return_pct(history: MarketHistory) -> Optional[float]:
    if len(history.bars) < 2 or history.bars[0].close == 0:
        return None
    first = history.bars[0].close
    last = history.bars[-1].close
    return round(((last - first) / first) * 100.0, 2)


def get_ticker_snapshot(ticker: str) -> TickerSnapshot:
    """Return a compact live snapshot from daily closes. Missing fields stay None."""
    requested = display_ticker(ticker) or "UNKNOWN"
    history = get_price_history(requested, lookback_days=_YEAR_LOOKBACK_DAYS)
    six_month = get_price_history(requested)
    live = history.source == "yfinance"
    year_bars = history.bars[-252:] if live and history.bars else []
    return TickerSnapshot(
        ticker=requested,
        price=history.last_close if live else None,
        return_6m_pct=_return_pct(six_month) if six_month.source == "yfinance" else None,
        high_52w=max((bar.close for bar in year_bars), default=None),
        low_52w=min((bar.close for bar in year_bars), default=None),
    )


def _aligned_returns(left: MarketHistory, right: MarketHistory) -> tuple[list[float], list[float], list[float], list[float]]:
    right_map = {bar.date: bar.close for bar in right.bars}
    left_closes: list[float] = []
    right_closes: list[float] = []
    for bar in left.bars:
        other = right_map.get(bar.date)
        if other is None:
            continue
        left_closes.append(bar.close)
        right_closes.append(other)
    left_rets: list[float] = []
    right_rets: list[float] = []
    for index in range(1, len(left_closes)):
        if left_closes[index - 1] == 0 or right_closes[index - 1] == 0:
            continue
        left_rets.append((left_closes[index] / left_closes[index - 1]) - 1.0)
        right_rets.append((right_closes[index] / right_closes[index - 1]) - 1.0)
    return left_closes, right_closes, left_rets, right_rets


def _corr(xs: list[float], ys: list[float]) -> Optional[float]:
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    mx = sum(xs[:n]) / n
    my = sum(ys[:n]) / n
    num = sum((xs[i] - mx) * (ys[i] - my) for i in range(n))
    dx = sum((xs[i] - mx) ** 2 for i in range(n)) ** 0.5
    dy = sum((ys[i] - my) ** 2 for i in range(n)) ** 0.5
    if dx == 0 or dy == 0:
        return None
    return round(num / (dx * dy), 4)


def _beta(asset: list[float], bench: list[float]) -> Optional[float]:
    n = min(len(asset), len(bench))
    if n < 3:
        return None
    ma = sum(asset[:n]) / n
    mb = sum(bench[:n]) / n
    var = sum((bench[i] - mb) ** 2 for i in range(n))
    if var == 0:
        return None
    cov = sum((asset[i] - ma) * (bench[i] - mb) for i in range(n))
    return round(cov / var, 4)


def pair_stats_from_history(ticker: str, benchmark: str, left: MarketHistory, right: MarketHistory) -> PairStats:
    left_closes, right_closes, left_rets, right_rets = _aligned_returns(left, right)
    rel = None
    if left_closes and right_closes and left_closes[0] and right_closes[0]:
        left_ret = ((left_closes[-1] / left_closes[0]) - 1.0) * 100.0
        right_ret = ((right_closes[-1] / right_closes[0]) - 1.0) * 100.0
        rel = round(left_ret - right_ret, 2)
    return PairStats(
        ticker=display_ticker(ticker),
        benchmark=display_ticker(benchmark),
        correlation_6m=_corr(left_rets, right_rets),
        beta_6m=_beta(left_rets, right_rets),
        rel_return_6m_pct=rel,
    )


def _statement_frame(ticker_obj: object, *attrs: str) -> object:
    for attr in attrs:
        frame = getattr(ticker_obj, attr, None)
        if frame is None:
            continue
        if getattr(frame, "empty", False):
            continue
        return frame
    return None


def _statement_values(frame: object, names: tuple[str, ...]) -> list[float]:
    if frame is None:
        return []
    index = getattr(frame, "index", None)
    if index is None:
        return []
    lookup = {str(item).strip().lower(): item for item in index}
    for name in names:
        row_name = lookup.get(name.lower())
        if row_name is None:
            continue
        try:
            series = frame.loc[row_name]  # type: ignore[index]
        except Exception:  # noqa: BLE001 — statement rows vary by issuer
            continue
        values: list[float] = []
        raw_values: list[object]
        if hasattr(series, "tolist"):
            listed = series.tolist()
            raw_values = listed if isinstance(listed, list) else [listed]
        else:
            raw_values = [series]
        for item in raw_values:
            number = _finite(item)
            if number is not None:
                values.append(number)
        if values:
            return values
    return []


def _first_statement(frame: object, names: tuple[str, ...]) -> Optional[float]:
    values = _statement_values(frame, names)
    return values[0] if values else None


def get_financials(ticker: str) -> TickerFinancials:
    """Return structured fundamentals. Missing fields stay None; never raises."""
    requested = display_ticker(ticker) or "UNKNOWN"
    empty = TickerFinancials(ticker=requested)
    try:
        import yfinance as yf

        handle = yf.Ticker(resolve_symbol(requested))
        balance = _statement_frame(handle, "balance_sheet", "quarterly_balance_sheet")
        income = _statement_frame(handle, "financials", "income_stmt", "quarterly_financials", "quarterly_income_stmt")
        cashflow = _statement_frame(handle, "cashflow", "quarterly_cashflow")

        market_cap = None
        total_debt = _first_statement(balance, ("Total Debt", "Long Term Debt", "Net Debt"))
        total_cash = _first_statement(
            balance,
            ("Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments", "Cash"),
        )
        ebitda = _first_statement(income, ("EBITDA", "Normalized EBITDA"))
        free_cash_flow = _first_statement(cashflow, ("Free Cash Flow",))
        equity = _first_statement(
            balance,
            ("Stockholders Equity", "Total Equity Gross Minority Interest", "Common Stock Equity"),
        )
        debt_to_equity = None
        if total_debt is not None and equity not in {None, 0}:
            debt_to_equity = round((total_debt / equity) * 100.0, 2)
        revenues = _statement_values(income, ("Total Revenue", "Operating Revenue", "Revenue"))
        revenue_growth_pct = None
        if len(revenues) >= 2 and revenues[1] != 0:
            revenue_growth_pct = round(((revenues[0] - revenues[1]) / abs(revenues[1])) * 100.0, 2)
        operating_income = _first_statement(income, ("Operating Income", "EBIT"))
        revenue = _first_statement(income, ("Total Revenue", "Operating Revenue", "Revenue"))
        operating_margin_pct = None
        if operating_income is not None and revenue not in {None, 0}:
            operating_margin_pct = round((operating_income / revenue) * 100.0, 2)

        net_debt = None
        if total_debt is not None and total_cash is not None:
            net_debt = round(total_debt - total_cash, 2)
        elif total_debt is not None:
            net_debt = total_debt
        net_debt_to_ebitda = None
        if net_debt is not None and ebitda not in {None, 0}:
            net_debt_to_ebitda = round(net_debt / ebitda, 2)

        return TickerFinancials(
            ticker=requested,
            market_cap=market_cap,
            total_debt=total_debt,
            total_cash=total_cash,
            net_debt=net_debt,
            ebitda=ebitda,
            debt_to_equity=debt_to_equity,
            net_debt_to_ebitda=net_debt_to_ebitda,
            revenue_growth_pct=revenue_growth_pct,
            operating_margin_pct=operating_margin_pct,
            free_cash_flow=free_cash_flow,
        )
    except Exception as exc:  # noqa: BLE001 — fundamentals must never crash the API
        return empty.model_copy(update={"error": f"yfinance error: {exc}"})


def evaluate_driver_formula(formula: str) -> DriverFormulaResult:
    """Evaluate a driver formula and return last values only. Never returns OHLCV."""
    kind, tokens = parse_chart_formula(formula)
    requested = (formula or "").strip().upper()
    if not tokens:
        return DriverFormulaResult(formula=requested, error="Formula is not yfinance-fetchable")
    prefetch_price_histories(tokens)
    histories = {token: get_price_history(token) for token in tokens}
    last_values: dict[str, float] = {}
    for token, history in histories.items():
        if history.last_close is not None and history.source == "yfinance":
            last_values[token] = history.last_close
    if kind == "ratio":
        left = histories[tokens[0]]
        right = histories[tokens[1]]
        if (
            left.source != "yfinance"
            or right.source != "yfinance"
            or left.last_close is None
            or right.last_close in {None, 0}
        ):
            return DriverFormulaResult(
                formula=requested,
                kind=kind,
                tokens=tokens,
                last_values=last_values,
                error="Market data unavailable for ratio formula",
            )
        last = round(left.last_close / right.last_close, 6)
        left_map = {bar.date: bar.close for bar in left.bars}
        ratios: list[float] = []
        for bar in right.bars:
            other = left_map.get(bar.date)
            if other is None or bar.close == 0:
                continue
            ratios.append(other / bar.close)
        return_6m = None
        if len(ratios) >= 2 and ratios[0] != 0:
            return_6m = round(((ratios[-1] / ratios[0]) - 1.0) * 100.0, 2)
        return DriverFormulaResult(
            formula=requested,
            kind=kind,
            tokens=tokens,
            last=last,
            return_6m_pct=return_6m,
            last_values=last_values,
        )
    primary = histories[tokens[0]]
    if primary.source != "yfinance" or primary.last_close is None:
        return DriverFormulaResult(
            formula=requested,
            kind=kind,
            tokens=tokens,
            last_values=last_values,
            error="Market data unavailable for driver formula",
        )
    return DriverFormulaResult(
        formula=requested,
        kind=kind,
        tokens=tokens,
        last=primary.last_close,
        return_6m_pct=_return_pct(primary),
        last_values=last_values,
    )


def get_pair_stats(ticker: str, benchmark: str = "SPY") -> PairStats:
    """Return 6-month correlation, beta, and relative return versus a benchmark."""
    prefetch_price_histories([ticker, benchmark])
    left = get_price_history(ticker)
    right = get_price_history(benchmark)
    if left.source != "yfinance" or right.source != "yfinance":
        return PairStats(ticker=display_ticker(ticker), benchmark=display_ticker(benchmark))
    return pair_stats_from_history(ticker, benchmark, left, right)


def evaluate_price_rule(
    observable: Observable,
    history: Optional[MarketHistory] = None,
) -> Observable:
    """Evaluate a price_rule observable in pure Python.

    Operators:
    - ``lt``: last ``days`` closes are all strictly below ``threshold``
    - ``gt``: last ``days`` closes are all strictly above ``threshold``
    - ``pct_below_high``: last close is at least ``threshold`` percent below
      the highest close in the last ``days`` sessions
    """
    if observable.rule_type != "price_rule":
        return observable

    checked_at = _today().isoformat()
    ticker = display_ticker(observable.ticker or "")
    if not ticker or observable.operator is None or observable.threshold is None:
        return observable.model_copy(
            update={
                "evidence": "Price rule is missing ticker, operator, or threshold.",
                "last_checked": checked_at,
            }
        )

    hist = history if history is not None else get_price_history(ticker)
    if hist.source == "offline_fallback" or not hist.bars:
        return observable.model_copy(
            update={
                "evidence": (
                    f"Market data unavailable for {ticker}; rule not re-evaluated. "
                    f"{hist.error or ''}"
                ).strip(),
                "last_checked": checked_at,
            }
        )

    closes = _window_closes(hist, observable.days)
    last_close = hist.last_close if hist.last_close is not None else closes[-1]
    fired = False
    detail = ""
    resolved = resolve_symbol(ticker)
    label = ticker if resolved == ticker else f"{ticker} ({resolved})"

    if observable.operator == "lt":
        fired = len(closes) >= observable.days and all(close < observable.threshold for close in closes)
        detail = (
            f"{label} last {len(closes)} close(s)={closes}; "
            f"rule lt {observable.threshold} for {observable.days} day(s)"
        )
    elif observable.operator == "gt":
        fired = len(closes) >= observable.days and all(close > observable.threshold for close in closes)
        detail = (
            f"{label} last {len(closes)} close(s)={closes}; "
            f"rule gt {observable.threshold} for {observable.days} day(s)"
        )
    elif observable.operator == "pct_below_high":
        lookback = [bar.close for bar in hist.bars[-max(1, observable.days) :]]
        peak = max(lookback) if lookback else last_close
        drawdown_pct = 0.0 if peak <= 0 else ((peak - last_close) / peak) * 100.0
        fired = drawdown_pct >= observable.threshold
        detail = (
            f"{label} last close {last_close} is {drawdown_pct:.2f}% below "
            f"{observable.days}-session high {peak}; threshold {observable.threshold}%"
        )

    status = observable.status
    if fired:
        if observable.kind == "invalidation":
            status = "broken"
        elif observable.kind == "entry":
            status = "triggered"
        else:
            status = "triggered"
    elif observable.kind == "invalidation" and observable.status == "broken":
        status = "broken"
    else:
        status = "holding"

    return observable.model_copy(
        update={
            "status": status,
            "evidence": detail + ("; rule fired" if fired else "; rule holding"),
            "last_checked": checked_at,
        }
    )


def evaluate_price_rule_values(
    ticker: str,
    operator: str,
    threshold: float,
    days: int = 1,
) -> dict:
    """Registry-facing helper around the Observable evaluator."""
    observable = Observable(
        id="tool-price-rule",
        kind="confirmation",
        description=f"{ticker} {operator} {threshold} for {days}d",
        rule_type="price_rule",
        ticker=ticker,
        operator=operator,  # type: ignore[arg-type]
        threshold=threshold,
        days=days,
    )
    return evaluate_price_rule(observable).model_dump()


_RATES_TOKENS = ("rate", "treasury", "bond", "duration", "curve", "macro")
_COMMODITY_MACRO = {
    "copper": "COPPER",
    "gold": "GOLD",
    "oil": "WTI",
    "wti": "WTI",
    "brent": "BRENT",
}
_BOND_TICKERS = {"TLT", "IEF", "SHY", "IEI", "TLH", "TBT", "TMF", "EDV", "GOVT", "VGIT", "VGLT"}
_FORMULA_TOKEN = re.compile(r"^[A-Z0-9^][A-Z0-9.^:=\-]{0,20}$")


def rebase_points(history: MarketHistory) -> list[ChartPoint]:
    if not history.bars or history.bars[0].close == 0:
        return []
    base = history.bars[0].close
    return [ChartPoint(date=bar.date, value=round((bar.close / base) * 100.0, 4)) for bar in history.bars]


def raw_points(history: MarketHistory) -> list[ChartPoint]:
    return [ChartPoint(date=bar.date, value=bar.close) for bar in history.bars]


def _series_from_history(ticker: str, history: MarketHistory, *, rebase: bool) -> ChartSeries:
    points = rebase_points(history) if rebase else raw_points(history)
    label = ticker if resolve_symbol(ticker) == ticker else f"{ticker} ({resolve_symbol(ticker)})"
    return ChartSeries(
        ticker=ticker,
        label=label,
        points=points,
        last=points[-1].value if points else None,
    )


def _thesis_tickers(thesis: Thesis) -> list[str]:
    found: list[str] = []
    for position in thesis.positions:
        ticker = position.ticker.strip().upper()
        if ticker and ticker not in found:
            found.append(ticker)
    return found


def _is_rates_or_macro(thesis: Thesis) -> bool:
    blob = f"{thesis.market} {' '.join(thesis.theme_tags)} {thesis.title}".lower()
    return any(token in blob for token in _RATES_TOKENS)


def _is_commodities(thesis: Thesis) -> bool:
    blob = f"{thesis.market} {' '.join(thesis.theme_tags)} {thesis.title}".lower()
    return "commodit" in blob or any(token in blob for token in _COMMODITY_MACRO)


def _macro_symbol(thesis: Thesis) -> str | None:
    for observable in thesis.observables:
        ticker = (observable.ticker or "").upper()
        if observable.rule_type == "price_rule" and ticker in MACRO_ALIASES:
            return ticker
    if _is_rates_or_macro(thesis):
        return "US10Y"
    if _is_commodities(thesis):
        blob = f"{thesis.market} {' '.join(thesis.theme_tags)} {thesis.title}".lower()
        for token, symbol in _COMMODITY_MACRO.items():
            if token in blob:
                return symbol
    return None


def _macro_threshold(thesis: Thesis, symbol: str) -> tuple[float | None, str]:
    for observable in thesis.observables:
        if observable.rule_type == "price_rule" and (observable.ticker or "").upper() == symbol:
            if observable.threshold is not None:
                return observable.threshold, f"{symbol} {observable.operator} {observable.threshold}"
    return None, ""


def _relative_pair(thesis: Thesis) -> tuple[str, str] | None:
    tickers = _thesis_tickers(thesis)
    if not tickers:
        return None
    primary = next((item.ticker.upper() for item in thesis.positions if item.leg_type == "primary"), tickers[0])
    hedge = next((item.ticker.upper() for item in thesis.positions if item.leg_type == "hedge"), None)
    if hedge:
        return primary, hedge
    if len(tickers) >= 2:
        other = next((ticker for ticker in tickers if ticker != primary), "SPY")
        return primary, other
    if thesis.market and "equity" in thesis.market.lower():
        return primary, "SPY"
    return None


def _ratio_series(left: MarketHistory, right: MarketHistory, label: str) -> ChartSeries:
    right_map = {bar.date: bar.close for bar in right.bars}
    raw: list[tuple[str, float]] = []
    for bar in left.bars:
        other = right_map.get(bar.date)
        if other is None or other == 0:
            continue
        raw.append((bar.date, bar.close / other))
    if not raw or raw[0][1] == 0:
        return ChartSeries(ticker=label, label=label, points=[], last=None)
    base = raw[0][1]
    points = [ChartPoint(date=date, value=round((value / base) * 100.0, 4)) for date, value in raw]
    return ChartSeries(ticker=label, label=label, points=points, last=points[-1].value)


def parse_chart_formula(formula: str) -> tuple[str, list[str]]:
    """Parse a yfinance-fetchable chart formula: TICKER, A,B, or A/B."""
    raw = (formula or "").strip().upper()
    if not raw:
        return "", []
    compact = re.sub(r"\s+", "", raw)
    if compact.count("/") == 1:
        left, right = compact.split("/", 1)
        if _FORMULA_TOKEN.match(left) and _FORMULA_TOKEN.match(right) and left != right:
            return "ratio", [left, right]
        return "", []
    if "/" in compact:
        return "", []
    tokens: list[str] = []
    for part in re.split(r"[,;]+", raw):
        token = part.strip()
        if not token:
            continue
        if not _FORMULA_TOKEN.match(token):
            return "", []
        if token not in tokens:
            tokens.append(token)
        if len(tokens) > 4:
            return "", []
    if not tokens:
        return "", []
    return "series", tokens


def fallback_chart_spec(thesis: Thesis) -> ThesisChartSpec:
    """Heuristic chart spec used when the IC draft omits a fetchable formula."""
    macro = _macro_symbol(thesis)
    if macro:
        return ThesisChartSpec(
            title=f"{macro} ({resolve_symbol(macro)}) 12M",
            formula=macro,
            rebase=False,
            note="Macro factor behind the thesis.",
        )
    pair = _relative_pair(thesis)
    if pair:
        return ThesisChartSpec(
            title=f"{pair[0]} / {pair[1]}",
            formula=f"{pair[0]}/{pair[1]}",
            rebase=True,
            note="Relative strength of the thesis expression.",
        )
    tickers = _thesis_tickers(thesis)
    primary = tickers[0] if tickers else "SPY"
    if primary == "SPY":
        return ThesisChartSpec(title="SPY 12M", formula="SPY", rebase=True, note="")
    return ThesisChartSpec(
        title=f"{primary} / SPY",
        formula=f"{primary}/SPY",
        rebase=True,
        note="Primary expression versus the equity benchmark.",
    )


def _default_rebase(kind: str, tokens: list[str]) -> bool:
    if kind == "ratio" or len(tokens) > 1:
        return True
    token = tokens[0]
    return not (token in MACRO_ALIASES or token.startswith("^") or "=" in token)


def _chart_title(title: str) -> str:
    cleaned = title.strip()
    if cleaned.endswith(" 6M"):
        return f"{cleaned[:-3]}12M"
    return cleaned


def chart_from_spec(thesis: Thesis, spec: ThesisChartSpec) -> MacroContextChart | None:
    """Build a thesis-support chart from a stored formula. Never sends prices to an LLM."""
    kind, tokens = parse_chart_formula(spec.formula)
    if not tokens:
        return None
    prefetch_price_histories(tokens, lookback_days=_CHART_LOOKBACK_DAYS)
    title = _chart_title(spec.title.strip() or spec.formula.strip())
    rebase = spec.rebase if spec.rebase is not None else _default_rebase(kind, tokens)
    if kind == "ratio":
        left = get_price_history(tokens[0], lookback_days=_CHART_LOOKBACK_DAYS)
        right = get_price_history(tokens[1], lookback_days=_CHART_LOOKBACK_DAYS)
        label = f"{tokens[0]} / {tokens[1]}"
        series = _ratio_series(left, right, label)
        if not series.points:
            return None
        return MacroContextChart(
            kind="thesis",
            title=title,
            series=[series],
            note=spec.note,
        )
    series_list = [
        item
        for item in (
            _series_from_history(
                token,
                get_price_history(token, lookback_days=_CHART_LOOKBACK_DAYS),
                rebase=rebase,
            )
            for token in tokens
        )
        if item.points
    ]
    if not series_list:
        return None
    threshold = None
    threshold_label = ""
    if len(tokens) == 1 and tokens[0] in MACRO_ALIASES:
        threshold, threshold_label = _macro_threshold(thesis, tokens[0])
    return MacroContextChart(
        kind="thesis",
        title=title,
        series=series_list,
        threshold=threshold,
        threshold_label=threshold_label,
        note=spec.note,
    )


def _heuristic_context(thesis: Thesis) -> MacroContextChart | None:
    tickers = _thesis_tickers(thesis)
    macro = _macro_symbol(thesis)
    if macro:
        threshold, threshold_label = _macro_threshold(thesis, macro)
        return MacroContextChart(
            kind="macro",
            title=f"{macro} ({resolve_symbol(macro)}) 12M",
            series=[
                _series_from_history(
                    macro,
                    get_price_history(macro, lookback_days=_CHART_LOOKBACK_DAYS),
                    rebase=False,
                )
            ],
            threshold=threshold,
            threshold_label=threshold_label,
        )
    pair = _relative_pair(thesis)
    if pair and not any(ticker in _BOND_TICKERS for ticker in tickers):
        prefetch_price_histories(pair, lookback_days=_CHART_LOOKBACK_DAYS)
        left = get_price_history(pair[0], lookback_days=_CHART_LOOKBACK_DAYS)
        right = get_price_history(pair[1], lookback_days=_CHART_LOOKBACK_DAYS)
        label = f"{pair[0]} / {pair[1]}"
        return MacroContextChart(
            kind="relative_strength",
            title=f"Relative strength {label}",
            series=[_ratio_series(left, right, label)],
        )
    return None


def _chart_fetch_tickers(thesis: Thesis) -> list[str]:
    tickers = _thesis_tickers(thesis)
    needed = list(tickers)
    if "SPY" not in needed:
        needed.append("SPY")
    if thesis.thesis_chart and thesis.thesis_chart.formula:
        _kind, tokens = parse_chart_formula(thesis.thesis_chart.formula)
        for token in tokens:
            if token not in needed:
                needed.append(token)
    else:
        macro = _macro_symbol(thesis)
        if macro and macro not in needed:
            needed.append(macro)
        pair = _relative_pair(thesis)
        if pair:
            for token in pair:
                if token not in needed:
                    needed.append(token)
    return needed


def build_thesis_charts(thesis: Thesis) -> ThesisCharts:
    """Return rebased leg series, a thesis-support chart, and 52-week range gauges."""
    tickers = _thesis_tickers(thesis)
    prefetch_price_histories(_chart_fetch_tickers(thesis), lookback_days=_YEAR_LOOKBACK_DAYS)
    leg_tickers = list(tickers)
    if "SPY" not in leg_tickers:
        leg_tickers.append("SPY")
    legs = [
        _series_from_history(ticker, get_price_history(ticker, lookback_days=_CHART_LOOKBACK_DAYS), rebase=True)
        for ticker in leg_tickers
    ]

    context: MacroContextChart | None = None
    if thesis.thesis_chart and thesis.thesis_chart.formula:
        context = chart_from_spec(thesis, thesis.thesis_chart)
    if context is None:
        context = _heuristic_context(thesis)

    ranges: list[RangeGauge] = []
    for ticker in tickers:
        history = get_price_history(ticker, lookback_days=_YEAR_LOOKBACK_DAYS)
        year_bars = history.bars[-252:] if history.bars else []
        live = history.source == "yfinance"
        ranges.append(
            RangeGauge(
                ticker=ticker,
                low_52w=min((bar.close for bar in year_bars), default=None) if live else None,
                high_52w=max((bar.close for bar in year_bars), default=None) if live else None,
                price=history.last_close,
            )
        )
    return ThesisCharts(legs=legs, context=context, ranges=ranges)
