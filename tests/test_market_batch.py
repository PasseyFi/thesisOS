"""Batched yfinance downloads and history-only snapshots."""

from __future__ import annotations

import pandas as pd

from backend.tools.market_data import (
    clear_quote_cache,
    get_price_history,
    get_ticker_snapshot,
    prefetch_price_histories,
)


def _multi_close_frame(closes: dict[str, list[float]]) -> pd.DataFrame:
    index = pd.to_datetime([f"2026-12-{day:02d}" for day in range(1, len(next(iter(closes.values()))) + 1)])
    columns = pd.MultiIndex.from_product([["Close", "High", "Low", "Open", "Volume"], list(closes)])
    frame = pd.DataFrame(index=index, columns=columns, dtype=float)
    for ticker, values in closes.items():
        frame[("Close", ticker)] = values
        frame[("High", ticker)] = values
        frame[("Low", ticker)] = values
        frame[("Open", ticker)] = values
        frame[("Volume", ticker)] = 1_000_000
    return frame


def test_prefetch_downloads_all_symbols_once(monkeypatch) -> None:
    clear_quote_cache()
    calls: list[object] = []

    def fake_download(symbols, **_kwargs):
        calls.append(symbols)
        assert isinstance(symbols, list)
        return _multi_close_frame({symbol: [10.0, 11.0, 12.0] for symbol in symbols})

    class BoomTicker:
        def __init__(self, _symbol: str) -> None:
            raise AssertionError("ticker.info must not be queried")

        @property
        def info(self) -> dict:
            raise AssertionError("ticker.info must not be queried")

    monkeypatch.setattr("yfinance.download", fake_download)
    monkeypatch.setattr("yfinance.Ticker", BoomTicker)

    histories = prefetch_price_histories(["VRT", "SPY", "US10Y"])
    assert len(calls) == 1
    assert calls[0] == ["VRT", "SPY", "^TNX"]
    assert histories["VRT"].last_close == 12.0
    assert histories["SPY"].source == "yfinance"
    assert get_price_history("VRT").last_close == 12.0
    snapshot = get_ticker_snapshot("VRT")
    assert snapshot.price == 12.0
    assert snapshot.market_cap is None
    assert snapshot.forward_pe is None
    assert len(calls) == 1
    clear_quote_cache()


def test_prefetch_reuses_cache_for_later_single_ticker(monkeypatch) -> None:
    clear_quote_cache()
    calls = {"n": 0}

    def fake_download(symbols, **_kwargs):
        calls["n"] += 1
        return _multi_close_frame({symbol: [20.0, 21.0] for symbol in symbols})

    monkeypatch.setattr("yfinance.download", fake_download)
    prefetch_price_histories(["CEG", "ETN"])
    history = get_price_history("CEG")
    assert history.last_close == 21.0
    assert calls["n"] == 1
    clear_quote_cache()
