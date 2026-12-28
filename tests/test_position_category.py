"""Ticker category defaults and inference."""

from __future__ import annotations

from backend.models import Position, infer_asset_category


def test_missing_category_is_inferred_from_ticker() -> None:
    assert infer_asset_category("VRT") == "stock"
    assert infer_asset_category("FCX") == "metals"
    assert infer_asset_category("TLT") == "bonds"
    assert infer_asset_category("UUP") == "misc"
    assert Position.model_validate({"ticker": "GLD"}).category == "metals"
    assert Position.model_validate({"ticker": "VRT", "category": "misc"}).category == "misc"
    assert Position(ticker="CEG").category == "stock"
