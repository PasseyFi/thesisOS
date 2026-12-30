"""Deterministic portfolio volatility, sizing, correlation, and stress tests.

All market history is loaded through ``backend.tools.market_data``. This module
never reads or writes workspace files.
"""

from __future__ import annotations

from typing import Iterable, Literal, Optional

import numpy as np
import pandas as pd

from backend.models import (
    ApplySizingRequest,
    CorrelationMatrix,
    HighCorrPair,
    Portfolio,
    PortfolioRiskReport,
    RiskPositionRow,
    SizingMode,
    StressTestResult,
    Thesis,
    ThesisCorrPair,
    ThesisCorrelationMatrix,
    ThesisRiskRow,
)
from backend.tools.market_data import get_price_history, prefetch_price_histories

TRADING_DAYS = 252
LOOKBACK_RETURNS = 126
CONVICTION_MULTIPLIER = {"low": 0.5, "medium": 1.0, "high": 1.5}
OPEN_STATUSES = {"active", "watching", "candidate"}
MACRO_BENCHMARKS = ("SPY", "US10Y", "DXY", "WTI")
YIELD_BENCHMARKS = {"US10Y"}

_STRESS_SPECS: tuple[tuple[str, str, str, float, bool], ...] = (
    ("SPY -10%", "SPY", "SPY", -0.10, False),
    ("SPY +10%", "SPY", "SPY", 0.10, False),
    ("US10Y +50bps", "US10Y", "US10Y", 0.50, True),
    ("WTI +20%", "WTI", "WTI", 0.20, False),
)


def _history_series(ticker: str) -> tuple[pd.Series, Optional[float], Optional[str]]:
    history = get_price_history(ticker)
    if not history.bars:
        return pd.Series(dtype=float), history.last_close, history.error
    index = [bar.date for bar in history.bars]
    values = [bar.close for bar in history.bars]
    series = pd.Series(values, index=index, dtype=float)
    series = series[~series.index.duplicated(keep="last")].sort_index()
    warning = history.error if history.source != "yfinance" else None
    return series, history.last_close, warning


def _simple_returns(prices: pd.Series) -> pd.Series:
    return prices.pct_change().replace([np.inf, -np.inf], np.nan).dropna()


def _yield_changes(prices: pd.Series) -> pd.Series:
    return prices.diff().replace([np.inf, -np.inf], np.nan).dropna()


def load_return_frame(
    tickers: Iterable[str],
    *,
    lookback: int = LOOKBACK_RETURNS,
) -> tuple[pd.DataFrame, dict[str, Optional[float]], list[str]]:
    """Return aligned daily simple returns, last prices, and warnings."""
    warnings: list[str] = []
    prices: dict[str, pd.Series] = {}
    last_prices: dict[str, Optional[float]] = {}
    unique: list[str] = []
    for raw in tickers:
        ticker = raw.strip().upper()
        if ticker and ticker not in unique:
            unique.append(ticker)
    prefetch_price_histories(unique)
    for ticker in unique:
        series, last_close, warning = _history_series(ticker)
        last_prices[ticker] = last_close
        if series.empty:
            warnings.append(f"{ticker}: no price history available.")
            continue
        if warning:
            warnings.append(f"{ticker}: {warning}")
        prices[ticker] = series

    if not prices:
        return pd.DataFrame(), last_prices, warnings

    frame = pd.DataFrame(prices).sort_index()
    returns = frame.pct_change().replace([np.inf, -np.inf], np.nan).dropna(how="any")
    if lookback > 0 and len(returns) > lookback:
        returns = returns.iloc[-lookback:]
    missing = [ticker for ticker in {item.strip().upper() for item in tickers} if ticker not in returns.columns]
    for ticker in missing:
        if ticker and not any(item.startswith(f"{ticker}:") for item in warnings):
            warnings.append(f"{ticker}: dropped from the aligned return matrix.")
    return returns, last_prices, warnings


def load_benchmark_changes(
    *,
    lookback: int = LOOKBACK_RETURNS,
) -> tuple[pd.DataFrame, list[str]]:
    warnings: list[str] = []
    columns: dict[str, pd.Series] = {}
    prefetch_price_histories(MACRO_BENCHMARKS)
    for ticker in MACRO_BENCHMARKS:
        series, _last, warning = _history_series(ticker)
        if series.empty:
            warnings.append(f"{ticker}: no benchmark history available.")
            continue
        if warning:
            warnings.append(f"{ticker}: {warning}")
        columns[ticker] = _yield_changes(series) if ticker in YIELD_BENCHMARKS else _simple_returns(series)
    if not columns:
        return pd.DataFrame(), warnings
    frame = pd.DataFrame(columns).sort_index()
    if lookback > 0 and len(frame) > lookback:
        frame = frame.iloc[-lookback:]
    return frame, warnings


def signed_weight(size_pct: float, direction: str) -> float:
    weight = abs(size_pct) / 100.0
    return -weight if direction == "short" else weight


def annualized_covariance(returns: pd.DataFrame) -> pd.DataFrame:
    if returns.empty:
        return pd.DataFrame()
    return returns.cov() * TRADING_DAYS


def annualized_vols(returns: pd.DataFrame) -> pd.Series:
    if returns.empty:
        return pd.Series(dtype=float)
    return returns.std(ddof=1) * np.sqrt(TRADING_DAYS)


def portfolio_volatility(weights: np.ndarray, cov: np.ndarray) -> float:
    if weights.size == 0 or cov.size == 0:
        return 0.0
    variance = float(weights.T @ cov @ weights)
    return float(np.sqrt(max(variance, 0.0)))


def risk_shares(weights: np.ndarray, cov: np.ndarray) -> np.ndarray:
    vol = portfolio_volatility(weights, cov)
    if vol <= 1e-12 or weights.size == 0:
        return np.zeros_like(weights)
    marginal = cov @ weights
    return (weights * marginal) / (vol**2)


def _active_positions(theses: list[Thesis]) -> list[tuple[Thesis, object]]:
    rows: list[tuple[Thesis, object]] = []
    for thesis in theses:
        if thesis.status not in OPEN_STATUSES:
            continue
        for position in thesis.positions:
            if not position.ticker.strip():
                continue
            # Active theses appear on the book even before the CIO applies size.
            if thesis.status == "active" or position.size_pct > 0:
                rows.append((thesis, position))
    return rows


def _pnl_pct(side: str, entry: float | None, live: float | None) -> float | None:
    if entry is None or live is None or entry == 0:
        return None
    raw = ((live - entry) / entry) * 100.0
    return round(-raw if side == "short" else raw, 2)


def _thesis_status(thesis: Thesis) -> Literal["intact", "weakening", "broken"]:
    if any(item.kind == "invalidation" and item.status == "broken" for item in thesis.observables):
        return "broken"
    if any(item.status == "weakening" for item in thesis.observables):
        return "weakening"
    return "intact"


def _last_checked(thesis: Thesis) -> Optional[str]:
    stamps = [item.last_checked for item in thesis.observables if item.last_checked]
    return max(stamps) if stamps else None


def _thesis_pnl(rows: list[RiskPositionRow]) -> Optional[float]:
    weighted = 0.0
    capital = 0.0
    for row in rows:
        if row.pnl_pct is None or row.current_size_pct <= 0:
            continue
        weighted += row.pnl_pct * row.current_size_pct
        capital += row.current_size_pct
    if capital <= 0:
        return None
    return round(weighted / capital, 2)


def _thesis_return_series(returns: pd.DataFrame, rows: list[RiskPositionRow]) -> pd.Series:
    series: Optional[pd.Series] = None
    for row in rows:
        if row.ticker not in returns.columns:
            continue
        contrib = returns[row.ticker] * row.signed_weight
        series = contrib if series is None else series.add(contrib, fill_value=0.0)
    if series is None:
        return pd.Series(dtype=float)
    return series.dropna()


def _ols_beta(portfolio: pd.Series, benchmark: pd.Series) -> Optional[float]:
    aligned = pd.concat([portfolio, benchmark], axis=1, join="inner").dropna()
    if len(aligned) < 10:
        return None
    y = aligned.iloc[:, 0].to_numpy(dtype=float)
    x = aligned.iloc[:, 1].to_numpy(dtype=float)
    variance = float(np.var(x, ddof=1))
    if variance <= 1e-16:
        return None
    covariance = float(np.cov(y, x, ddof=1)[0, 1])
    return covariance / variance


def _portfolio_return_series(returns: pd.DataFrame, ticker_weights: dict[str, float]) -> pd.Series:
    if returns.empty or not ticker_weights:
        return pd.Series(dtype=float)
    cols = [ticker for ticker in ticker_weights if ticker in returns.columns]
    if not cols:
        return pd.Series(dtype=float)
    weights = np.array([ticker_weights[ticker] for ticker in cols], dtype=float)
    values = returns[cols].to_numpy(dtype=float) @ weights
    return pd.Series(values, index=returns.index)


def _apply_caps(
    signed: np.ndarray,
    *,
    max_single_pos_pct: float,
    max_gross_pct: float,
) -> tuple[np.ndarray, bool]:
    capped = False
    limited = signed.copy()
    max_single = max_single_pos_pct / 100.0
    for index, weight in enumerate(limited):
        if abs(weight) > max_single + 1e-12:
            limited[index] = np.sign(weight) * max_single
            capped = True
    gross = float(np.abs(limited).sum())
    max_gross = max_gross_pct / 100.0
    if gross > max_gross + 1e-12 and gross > 0:
        limited *= max_gross / gross
        capped = True
    return limited, capped


def compute_recommended_sizing(
    *,
    current_signed: np.ndarray,
    vols: np.ndarray,
    cov: np.ndarray,
    convictions: np.ndarray,
    target_vol_pct: float = 12.0,
    mode: SizingMode = "inverse_vol",
    max_gross_pct: float = 100.0,
    max_single_pos_pct: float = 25.0,
    sides: np.ndarray | None = None,
) -> tuple[np.ndarray, float, bool]:
    """Return recommended signed weights, projected vol %, and capped flag."""
    target = max(target_vol_pct, 0.0) / 100.0
    n = current_signed.size
    if n == 0:
        return current_signed, 0.0, False

    if mode == "scale_current":
        raw = current_signed.copy()
    else:
        raw = np.zeros(n, dtype=float)
        for index in range(n):
            sigma = float(vols[index]) if index < len(vols) else 0.0
            conviction = float(convictions[index]) if index < len(convictions) else 1.0
            if current_signed[index] < 0 or (sides is not None and float(sides[index]) < 0):
                sign = -1.0
            else:
                sign = 1.0
            raw[index] = sign * (conviction / sigma) if sigma > 1e-8 else 0.0

    raw_vol = portfolio_volatility(raw, cov)
    if raw_vol <= 1e-12 or target <= 0:
        scaled = np.zeros(n, dtype=float)
    else:
        scaled = raw * (target / raw_vol)

    recommended, capped = _apply_caps(
        scaled,
        max_single_pos_pct=max_single_pos_pct,
        max_gross_pct=max_gross_pct,
    )
    projected = portfolio_volatility(recommended, cov) * 100.0
    unconstrained_gross = float(np.abs(scaled).sum()) * 100.0
    if unconstrained_gross > max_gross_pct + 1e-8:
        capped = True
    return recommended, projected, capped


def compute_portfolio_risk(
    theses: list[Thesis],
    portfolio: Portfolio,
    *,
    target_vol_pct: float = 12.0,
    mode: SizingMode = "inverse_vol",
    max_gross_pct: float = 100.0,
    max_single_pos_pct: float = 25.0,
    returns: Optional[pd.DataFrame] = None,
    last_prices: Optional[dict[str, Optional[float]]] = None,
    benchmark_changes: Optional[pd.DataFrame] = None,
) -> PortfolioRiskReport:
    warnings: list[str] = []
    active = _active_positions(theses)
    tickers = [position.ticker.strip().upper() for _thesis, position in active]
    unique_tickers = list(dict.fromkeys(tickers))

    if not active:
        return PortfolioRiskReport(
            portfolio_vol_pct=0.0,
            target_vol_pct=target_vol_pct,
            achievable_vol_pct=0.0,
            capped=False,
            gross_exposure_pct=0.0,
            net_exposure_pct=0.0,
            cash_pct=portfolio.cash_pct,
            projected_vol_pct=0.0,
            new_cash_pct=portfolio.cash_pct,
            mode=mode,
            max_gross_pct=max_gross_pct,
            max_single_pos_pct=max_single_pos_pct,
            warnings=["No tickers on the active book."],
        )

    if returns is None or benchmark_changes is None:
        needed = list(unique_tickers)
        if benchmark_changes is None:
            needed.extend(MACRO_BENCHMARKS)
        prefetch_price_histories(needed)

    if returns is None:
        returns, fetched_prices, fetch_warnings = load_return_frame(unique_tickers)
        warnings.extend(fetch_warnings)
        last_prices = fetched_prices
    else:
        last_prices = last_prices or {}
        returns = returns.copy()
        returns.columns = [str(col).upper() for col in returns.columns]

    if benchmark_changes is None:
        benchmark_changes, bench_warnings = load_benchmark_changes()
        warnings.extend(bench_warnings)

    usable = [ticker for ticker in unique_tickers if ticker in returns.columns]
    dropped = [ticker for ticker in unique_tickers if ticker not in usable]
    for ticker in dropped:
        warnings.append(f"{ticker}: excluded from risk calculations.")

    cov_frame = annualized_covariance(returns[usable]) if usable else pd.DataFrame()
    vol_series = annualized_vols(returns[usable]) if usable else pd.Series(dtype=float)

    ticker_weights: dict[str, float] = {ticker: 0.0 for ticker in usable}
    position_rows_meta: list[tuple[Thesis, object, str, float]] = []
    for thesis, position in active:
        ticker = position.ticker.strip().upper()
        weight = signed_weight(position.size_pct, position.direction)
        if ticker in ticker_weights:
            ticker_weights[ticker] += weight
        position_rows_meta.append((thesis, position, ticker, weight))

    weight_vec = np.array([ticker_weights[ticker] for ticker in usable], dtype=float)
    cov = cov_frame.reindex(index=usable, columns=usable).fillna(0.0).to_numpy(dtype=float) if usable else np.zeros((0, 0))
    port_vol = portfolio_volatility(weight_vec, cov)
    shares = risk_shares(weight_vec, cov)
    share_by_ticker = {ticker: float(shares[index]) for index, ticker in enumerate(usable)}

    current_signed = np.array([weight for _t, _p, ticker, weight in position_rows_meta if ticker in usable], dtype=float)
    current_vols = np.array(
        [float(vol_series.get(ticker, 0.0)) for _t, _p, ticker, _w in position_rows_meta if ticker in usable],
        dtype=float,
    )
    convictions = np.array(
        [
            CONVICTION_MULTIPLIER.get(thesis.conviction, 1.0)
            for thesis, _p, ticker, _w in position_rows_meta
            if ticker in usable
        ],
        dtype=float,
    )
    sides = np.array(
        [
            -1.0 if position.direction == "short" else 1.0
            for _thesis, position, ticker, _w in position_rows_meta
            if ticker in usable
        ],
        dtype=float,
    )

    # Position-level covariance uses one row per holding; duplicate tickers share the same series.
    pos_tickers = [ticker for _t, _p, ticker, _w in position_rows_meta if ticker in usable]
    if pos_tickers:
        pos_cov = (
            returns[pos_tickers].cov().to_numpy(dtype=float) * TRADING_DAYS
            if len(returns) > 1
            else np.zeros((len(pos_tickers), len(pos_tickers)))
        )
    else:
        pos_cov = np.zeros((0, 0))

    recommended, projected_vol, capped = compute_recommended_sizing(
        current_signed=current_signed,
        vols=current_vols,
        cov=pos_cov,
        convictions=convictions,
        target_vol_pct=target_vol_pct,
        mode=mode,
        max_gross_pct=max_gross_pct,
        max_single_pos_pct=max_single_pos_pct,
        sides=sides,
    )

    rec_index = 0
    positions: list[RiskPositionRow] = []
    ticker_position_count: dict[str, int] = {}
    for _thesis, _position, ticker, _weight in position_rows_meta:
        if ticker in usable:
            ticker_position_count[ticker] = ticker_position_count.get(ticker, 0) + 1

    for thesis, position, ticker, weight in position_rows_meta:
        live = last_prices.get(ticker) if last_prices else None
        if ticker not in usable:
            positions.append(
                RiskPositionRow(
                    ticker=ticker,
                    thesis_slug=thesis.slug,
                    thesis_title=thesis.title,
                    conviction=thesis.conviction,
                    side=position.direction,
                    current_size_pct=round(position.size_pct, 4),
                    signed_weight=round(weight, 6),
                    ann_vol_pct=0.0,
                    risk_share_pct=0.0,
                    recommended_size_pct=round(position.size_pct, 4),
                    delta_pct=0.0,
                    live_price=live,
                    pnl_pct=_pnl_pct(position.direction, position.entry_price, live),
                    status=_thesis_status(thesis),
                )
            )
            continue
        rec_signed = float(recommended[rec_index])
        rec_index += 1
        rec_size = abs(rec_signed) * 100.0
        ticker_share = share_by_ticker.get(ticker, 0.0)
        count = ticker_position_count.get(ticker, 1)
        # Split ticker-level risk share across duplicate holdings by signed weight.
        if abs(ticker_weights.get(ticker, 0.0)) > 1e-12:
            position_share = ticker_share * (weight / ticker_weights[ticker])
        else:
            position_share = ticker_share / count
        positions.append(
            RiskPositionRow(
                ticker=ticker,
                thesis_slug=thesis.slug,
                thesis_title=thesis.title,
                conviction=thesis.conviction,
                side=position.direction,
                current_size_pct=round(position.size_pct, 4),
                signed_weight=round(weight, 6),
                ann_vol_pct=round(float(vol_series.get(ticker, 0.0)) * 100.0, 4),
                risk_share_pct=round(position_share * 100.0, 4),
                recommended_size_pct=round(rec_size, 4),
                delta_pct=round(rec_size - position.size_pct, 4),
                live_price=live,
                pnl_pct=_pnl_pct(position.direction, position.entry_price, live),
                status=_thesis_status(thesis),
            )
        )

    usable_positions = [row for row in positions if row.ticker in usable]
    if usable_positions and pos_cov.size:
        rec_weights = np.array(
            [signed_weight(row.recommended_size_pct, row.side) for row in usable_positions],
            dtype=float,
        )
        rec_shares = risk_shares(rec_weights, pos_cov)
        rec_share_by_key = {
            (row.thesis_slug, row.ticker): float(rec_shares[index]) * 100.0
            for index, row in enumerate(usable_positions)
        }
        positions = [
            row.model_copy(
                update={
                    "recommended_risk_share_pct": round(
                        rec_share_by_key.get((row.thesis_slug, row.ticker), 0.0),
                        4,
                    )
                }
            )
            for row in positions
        ]

    thesis_rows: list[ThesisRiskRow] = []
    by_slug: dict[str, list[RiskPositionRow]] = {}
    for row in positions:
        by_slug.setdefault(row.thesis_slug, []).append(row)
    thesis_lookup = {thesis.slug: thesis for thesis in theses}
    for slug, rows in by_slug.items():
        thesis = thesis_lookup[slug]
        capital = sum(item.current_size_pct for item in rows)
        risk_share = sum(item.risk_share_pct for item in rows)
        rec_capital = sum(item.recommended_size_pct for item in rows)
        rec_risk = sum(item.recommended_risk_share_pct for item in rows)
        thesis_tickers = [item.ticker for item in rows if item.ticker in returns.columns]
        if thesis_tickers and len(returns) > 1:
            t_weights = np.array(
                [signed_weight(item.current_size_pct, item.side) for item in rows if item.ticker in returns.columns],
                dtype=float,
            )
            t_cov = returns[thesis_tickers].cov().to_numpy(dtype=float) * TRADING_DAYS
            thesis_vol = portfolio_volatility(t_weights, t_cov) * 100.0
        else:
            thesis_vol = 0.0
        thesis_rows.append(
            ThesisRiskRow(
                thesis_slug=slug,
                thesis_title=thesis.title,
                conviction=thesis.conviction,
                capital_weight_pct=round(capital, 4),
                risk_share_pct=round(risk_share, 4),
                thesis_vol_pct=round(thesis_vol, 4),
                status=_thesis_status(thesis),
                last_checked=_last_checked(thesis),
                observables_total=len(thesis.observables),
                observables_broken=sum(1 for item in thesis.observables if item.status == "broken"),
                pnl_pct=_thesis_pnl(rows),
                recommended_capital_weight_pct=round(rec_capital, 4),
                recommended_risk_share_pct=round(rec_risk, 4),
            )
        )

    corr_tickers = usable
    if corr_tickers and len(returns) > 1:
        corr = returns[corr_tickers].corr().fillna(0.0)
        values = [[round(float(corr.loc[a, b]), 4) for b in corr_tickers] for a in corr_tickers]
    else:
        values = []
    ticker_slugs: dict[str, set[str]] = {}
    for row in positions:
        ticker_slugs.setdefault(row.ticker, set()).add(row.thesis_slug)
    high_corr: list[HighCorrPair] = []
    for i, left in enumerate(corr_tickers):
        for j in range(i + 1, len(corr_tickers)):
            right = corr_tickers[j]
            value = values[i][j]
            same_thesis = bool(ticker_slugs.get(left, set()) & ticker_slugs.get(right, set()))
            if abs(value) >= 0.70 and not same_thesis:
                high_corr.append(HighCorrPair(ticker_a=left, ticker_b=right, correlation=value))

    thesis_series: dict[str, pd.Series] = {}
    for slug, rows in by_slug.items():
        series = _thesis_return_series(returns, rows)
        if not series.empty:
            thesis_series[slug] = series
    thesis_slugs = [row.thesis_slug for row in thesis_rows if row.thesis_slug in thesis_series]
    thesis_titles = [thesis_lookup[slug].title for slug in thesis_slugs]
    thesis_values: list[list[float]] = []
    thesis_pairs: list[ThesisCorrPair] = []
    if len(thesis_slugs) > 1:
        thesis_frame = pd.DataFrame({slug: thesis_series[slug] for slug in thesis_slugs}).dropna(how="any")
        if len(thesis_frame) > 1:
            thesis_corr = thesis_frame.corr().fillna(0.0)
            thesis_values = [
                [round(float(thesis_corr.loc[left, right]), 4) for right in thesis_slugs]
                for left in thesis_slugs
            ]
            for i, left in enumerate(thesis_slugs):
                for j in range(i + 1, len(thesis_slugs)):
                    right = thesis_slugs[j]
                    value = thesis_values[i][j]
                    if abs(value) >= 0.40:
                        thesis_pairs.append(
                            ThesisCorrPair(
                                slug_a=left,
                                slug_b=right,
                                title_a=thesis_lookup[left].title,
                                title_b=thesis_lookup[right].title,
                                correlation=value,
                            )
                        )
    elif len(thesis_slugs) == 1:
        thesis_values = [[1.0]]

    port_returns = _portfolio_return_series(returns, ticker_weights)
    stress: list[StressTestResult] = []
    for name, shock, benchmark, magnitude, is_yield in _STRESS_SPECS:
        beta = None
        pnl = None
        if not port_returns.empty and benchmark in benchmark_changes.columns:
            beta = _ols_beta(port_returns, benchmark_changes[benchmark])
            if beta is not None:
                pnl = round(beta * magnitude * 100.0, 4)
                beta = round(beta, 6)
        stress.append(
            StressTestResult(
                name=name,
                shock=shock,
                benchmark=benchmark,
                beta=beta,
                estimated_pnl_pct=pnl,
            )
        )
        del is_yield

    gross = sum(abs(position.size_pct) for _thesis, position in active)
    net = sum(signed_weight(position.size_pct, position.direction) * 100.0 for _thesis, position in active)
    new_gross = sum(row.recommended_size_pct for row in positions)
    return PortfolioRiskReport(
        portfolio_vol_pct=round(port_vol * 100.0, 4),
        target_vol_pct=round(target_vol_pct, 4),
        achievable_vol_pct=round(projected_vol, 4),
        capped=capped,
        gross_exposure_pct=round(gross, 4),
        net_exposure_pct=round(net, 4),
        cash_pct=round(portfolio.cash_pct, 4),
        projected_vol_pct=round(projected_vol, 4),
        new_cash_pct=round(100.0 - new_gross, 4),
        mode=mode,
        max_gross_pct=round(max_gross_pct, 4),
        max_single_pos_pct=round(max_single_pos_pct, 4),
        positions=positions,
        theses=thesis_rows,
        correlation_matrix=CorrelationMatrix(tickers=corr_tickers, values=values),
        high_corr_pairs=high_corr,
        thesis_correlation_matrix=ThesisCorrelationMatrix(
            slugs=thesis_slugs,
            titles=thesis_titles,
            values=thesis_values,
        ),
        thesis_corr_pairs=thesis_pairs,
        stress_tests=stress,
        warnings=warnings,
    )


def compute_thesis_vol(thesis: Thesis) -> Optional[float]:
    """Standalone annualized vol for one thesis. Zero-size books use equal signed weights."""
    positions = [position for position in thesis.positions if position.ticker.strip()]
    if not positions:
        return None
    tickers = [position.ticker.strip().upper() for position in positions]
    returns, _last, _warnings = load_return_frame(tickers)
    if returns.empty:
        return None
    sized = any(position.size_pct > 0 for position in positions)
    weights: list[float] = []
    used: list[str] = []
    equal = 1.0 / max(len(positions), 1)
    for position in positions:
        ticker = position.ticker.strip().upper()
        if ticker not in returns.columns:
            continue
        magnitude = (position.size_pct / 100.0) if sized else equal
        weights.append(-magnitude if position.direction == "short" else magnitude)
        used.append(ticker)
    if not used:
        return None
    cov = annualized_covariance(returns[used]).to_numpy()
    vol = portfolio_volatility(np.array(weights, dtype=float), cov)
    return round(vol * 100.0, 4)


def thesis_risk_summary(thesis: Thesis) -> dict[str, object]:
    """Compact vol/beta snapshot for scoped chat context. No disk I/O."""
    vol = compute_thesis_vol(thesis)
    tickers = [position.ticker.strip().upper() for position in thesis.positions if position.ticker.strip()]
    betas: dict[str, Optional[float]] = {}
    if tickers:
        returns, _last, _warnings = load_return_frame([*tickers, "SPY"])
        if not returns.empty and "SPY" in returns.columns:
            spy = returns["SPY"]
            for ticker in tickers:
                if ticker in returns.columns:
                    betas[ticker] = None if spy.empty else _ols_beta(returns[ticker], spy)
    return {
        "thesis_vol_pct": vol,
        "tickers": tickers,
        "betas_vs_spy": betas,
        "positions": [
            {
                "ticker": position.ticker,
                "direction": position.direction,
                "leg_type": position.leg_type,
                "size_pct": position.size_pct,
            }
            for position in thesis.positions
        ],
    }


def apply_sizing_request(payload: ApplySizingRequest) -> ApplySizingRequest:
    max_gross = min(max(payload.max_gross_pct, 1.0), 150.0)
    max_single = min(max(payload.max_single_pos_pct, 1.0), 100.0)
    target = min(max(payload.target_vol_pct, 1.0), 50.0)
    return payload.model_copy(
        update={
            "max_gross_pct": max_gross,
            "max_single_pos_pct": max_single,
            "target_vol_pct": target,
        }
    )
