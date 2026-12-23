"""Storage atomic writes and portfolio separation."""

from __future__ import annotations

from pathlib import Path

from backend.models import ChangelogEntry, Thesis
from backend.storage import (
    append_changelog,
    changelog_path,
    load_changelog,
    load_portfolio,
    load_thesis,
    save_thesis,
    thesis_json_path,
)


def test_save_thesis_is_atomic_and_leaves_no_tmp(isolated_data: Path) -> None:
    thesis = load_thesis("copper-structural-deficit")
    updated = thesis.model_copy(update={"timeframe": "18-24 months"})
    save_thesis(updated)

    path = thesis_json_path("copper-structural-deficit")
    tmp_path = path.with_name(path.name + ".tmp")
    assert path.is_file()
    assert not tmp_path.exists()
    reloaded = load_thesis("copper-structural-deficit")
    assert reloaded.timeframe == "18-24 months"
    Thesis.model_validate(reloaded.model_dump())


def test_changelog_append_is_atomic(isolated_data: Path) -> None:
    before = load_changelog("us-curve-steepener")
    append_changelog(
        "us-curve-steepener",
        ChangelogEntry(
            ts="2026-12-22T00:00:00Z",
            actor="cio",
            action="sized_position",
            summary="Atomic changelog append test.",
        ),
    )
    path = changelog_path("us-curve-steepener")
    tmp_path = path.with_name(path.name + ".tmp")
    after = load_changelog("us-curve-steepener")
    assert not tmp_path.exists()
    assert len(after) == len(before) + 1
    assert after[-1].summary == "Atomic changelog append test."


def test_portfolio_stays_separate_from_thesis_json(isolated_data: Path) -> None:
    thesis = load_thesis("ai-power-bottleneck")
    portfolio = load_portfolio()
    assert "cash_pct" not in thesis.model_dump()
    assert portfolio.cash_pct == 57.0
    assert (isolated_data / "portfolio.json").is_file()
    assert not (isolated_data / "theses" / "ai-power-bottleneck" / "portfolio.json").exists()
