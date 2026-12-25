"""yfinance wrapper, macro aliases, snapshots, pair stats, and price rules.

Watchtower must evaluate ``rule_type == "price_rule"`` observables here.
Raw OHLCV candles are never sent to an LLM.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from backend.models import (
    ChartPoint,
    ChartSeries,
    MacroContextChart,
    MarketHistory,
    Observable,
    PairStats,
    PriceBar,
    RangeGauge,
    Thesis,
    ThesisChartSpec,
    ThesisCharts,
    TickerSnapshot,
)

_LOOKBACK_DAYS = 183  # ~6 months of calendar days
_YEAR_LOOKBACK_DAYS = 370
_QUOTE_TTL_SEC = 60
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


def _offline_history(ticker: str, error: str) -> MarketHistory:
    """Deterministic synthetic 6-month daily closes so the UI never crashes offline."""
    seed = sum(ord(ch) for ch in ticker.upper()) or 1
    last = 40.0 + (seed % 280)
    bars: list[PriceBar] = []
    cursor = _today() - timedelta(days=_LOOKBACK_DAYS)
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


def get_cached_history(ticker: str, *, force: bool = False) -> tuple[MarketHistory, bool]:
    """Return price history, using a 60s in-memory cache unless ``force`` is set."""
    symbol = display_ticker(ticker)
    now = time.time()
    cached = _QUOTE_CACHE.get(symbol)
    if not force and cached and now - cached[0] < _QUOTE_TTL_SEC:
        return cached[1], True
    history = get_price_history(symbol)
    _QUOTE_CACHE[symbol] = (now, history)
    return history, False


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


def get_price_history(ticker: str, lookback_days: int = _LOOKBACK_DAYS) -> MarketHistory:
    """Return ~6 months of daily closes. Never raises on network or empty data."""
    requested = display_ticker(ticker)
    symbol = resolve_symbol(ticker)
    if not requested:
        return _offline_history("UNKNOWN", "Ticker is empty")

    try:
        import yfinance as yf

        end = _today() + timedelta(days=1)
        start = _today() - timedelta(days=lookback_days)
        frame = yf.download(
            symbol,
            start=start.isoformat(),
            end=end.isoformat(),
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=False,
        )
        if frame is None or frame.empty:
            return _offline_history(requested, "yfinance returned no rows")

        series = _close_series(frame)
        if series is None:
            return _offline_history(requested, "yfinance frame missing Close column")

        bars: list[PriceBar] = []
        for idx, value in series.items():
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
            return _offline_history(requested, "yfinance returned no usable closes")

        return MarketHistory(
            ticker=requested,
            bars=bars,
            last_close=bars[-1].close,
            as_of=bars[-1].date,
            source="yfinance",
            error=None,
        )
    except Exception as exc:  # noqa: BLE001 — market data must never crash the API
        return _offline_history(requested, f"yfinance error: {exc}")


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
    """Return a compact live snapshot. Missing fields stay None."""
    requested = display_ticker(ticker) or "UNKNOWN"
    history = get_price_history(requested, lookback_days=_YEAR_LOOKBACK_DAYS)
    year_bars = history.bars[-252:] if history.bars else []
    snapshot = TickerSnapshot(
        ticker=requested,
        price=history.last_close if history.source == "yfinance" else None,
        return_6m_pct=_return_pct(get_price_history(requested)),
        high_52w=max((bar.close for bar in year_bars), default=None),
        low_52w=min((bar.close for bar in year_bars), default=None),
    )
    try:
        import yfinance as yf

        info = yf.Ticker(resolve_symbol(requested)).info or {}
        earnings = None
        calendar = getattr(yf.Ticker(resolve_symbol(requested)), "calendar", None)
        if isinstance(calendar, dict):
            raw_earnings = calendar.get("Earnings Date") or calendar.get("earningsDate")
            if isinstance(raw_earnings, list) and raw_earnings:
                earnings = str(raw_earnings[0])[:10]
            elif raw_earnings:
                earnings = str(raw_earnings)[:10]
        return snapshot.model_copy(
            update={
                "price": snapshot.price or _finite(info.get("regularMarketPrice") or info.get("currentPrice")),
                "market_cap": _finite(info.get("marketCap")),
                "forward_pe": _finite(info.get("forwardPE")),
                "debt_to_equity": _finite(info.get("debtToEquity")),
                "next_earnings_date": earnings,
                "high_52w": snapshot.high_52w or _finite(info.get("fiftyTwoWeekHigh")),
                "low_52w": snapshot.low_52w or _finite(info.get("fiftyTwoWeekLow")),
            }
        )
    except Exception:  # noqa: BLE001 — snapshot fields stay optional
        return snapshot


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


def get_pair_stats(ticker: str, benchmark: str = "SPY") -> PairStats:
    """Return 6-month correlation, beta, and relative return versus a benchmark."""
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
            title=f"{macro} ({resolve_symbol(macro)}) 6M",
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
        return ThesisChartSpec(title="SPY 6M", formula="SPY", rebase=True, note="")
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


def chart_from_spec(thesis: Thesis, spec: ThesisChartSpec) -> MacroContextChart | None:
    """Build a thesis-support chart from a stored formula. Never sends prices to an LLM."""
    kind, tokens = parse_chart_formula(spec.formula)
    if not tokens:
        return None
    title = spec.title.strip() or spec.formula.strip()
    rebase = spec.rebase if spec.rebase is not None else _default_rebase(kind, tokens)
    if kind == "ratio":
        left = get_price_history(tokens[0])
        right = get_price_history(tokens[1])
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
        for item in (_series_from_history(token, get_price_history(token), rebase=rebase) for token in tokens)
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
            title=f"{macro} ({resolve_symbol(macro)}) 6M",
            series=[_series_from_history(macro, get_price_history(macro), rebase=False)],
            threshold=threshold,
            threshold_label=threshold_label,
        )
    pair = _relative_pair(thesis)
    if pair and not any(ticker in _BOND_TICKERS for ticker in tickers):
        left = get_price_history(pair[0])
        right = get_price_history(pair[1])
        label = f"{pair[0]} / {pair[1]}"
        return MacroContextChart(
            kind="relative_strength",
            title=f"Relative strength {label}",
            series=[_ratio_series(left, right, label)],
        )
    return None


def build_thesis_charts(thesis: Thesis) -> ThesisCharts:
    """Return rebased leg series, a thesis-support chart, and 52-week range gauges."""
    tickers = _thesis_tickers(thesis)
    leg_tickers = list(tickers)
    if "SPY" not in leg_tickers:
        leg_tickers.append("SPY")
    legs = [_series_from_history(ticker, get_price_history(ticker), rebase=True) for ticker in leg_tickers]

    context: MacroContextChart | None = None
    if thesis.thesis_chart and thesis.thesis_chart.formula:
        context = chart_from_spec(thesis, thesis.thesis_chart)
    if context is None:
        context = _heuristic_context(thesis)

    ranges: list[RangeGauge] = []
    for ticker in tickers:
        snapshot = get_ticker_snapshot(ticker)
        history = get_price_history(ticker, lookback_days=_YEAR_LOOKBACK_DAYS)
        ranges.append(
            RangeGauge(
                ticker=ticker,
                low_52w=snapshot.low_52w,
                high_52w=snapshot.high_52w,
                price=snapshot.price if snapshot.price is not None else history.last_close,
            )
        )
    return ThesisCharts(legs=legs, context=context, ranges=ranges)
