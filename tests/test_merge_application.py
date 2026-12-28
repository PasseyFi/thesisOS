"""CIO create and append-merge application."""

from __future__ import annotations

from pathlib import Path

from backend.desks.analyst import append_merge, create_thesis_from_claim
from backend.models import InboxClaim, MergeAppendRequest
from backend.storage import (
    artifacts_dir,
    changelog_path,
    load_changelog,
    load_inbox_claim,
    load_thesis,
    save_inbox_claim,
    sources_dir,
    thesis_exists,
    thesis_json_path,
)


def _claim(**overrides: object) -> InboxClaim:
    payload = {
        "id": "claim-test-1",
        "source_title": "Test Source",
        "author": "Test Author",
        "source_type": "letter",
        "date": "2026-12-20",
        "url": "https://example.com/test-source",
        "market": "AI / Utilities",
        "title": "Test Claim",
        "core_thesis": "Power equipment remains the scarce asset for AI clusters.",
        "contrarian_view": "The trade is crowded and capex can pause.",
        "tickers": ["VRT"],
        "timeframe": "6-12 months",
        "theme_tags": ["ai-capex", "power-generation"],
        "suggested_observables": [
            {"kind": "entry", "description": "Hyperscaler capex stays in expansion"},
            {"kind": "invalidation", "description": "VRT loses the interconnect backlog"},
        ],
        "relationship": "new",
        "target_thesis_slug": None,
        "merge_rationale": "",
        "proposed_diff_summary": "",
        "triage_status": "pending",
    }
    payload.update(overrides)
    return InboxClaim.model_validate(payload)


def test_create_writes_complete_workspace(isolated_data: Path) -> None:
    save_inbox_claim(
        _claim(
            id="claim-new",
            title="Uranium Term Contracting Deficit",
            market="Commodities",
            tickers=["CCJ", "URA"],
            core_thesis="Reactor restarts are outrunning mine supply in the term market.",
            theme_tags=["uranium", "nuclear-fuel"],
        )
    )
    thesis = create_thesis_from_claim("claim-new")
    assert thesis.status == "watching"
    assert thesis.visibility == "private"
    assert thesis.slug.startswith("uranium-term-contracting-deficit")
    assert thesis_exists(thesis.slug)
    assert thesis_json_path(thesis.slug).is_file()
    assert changelog_path(thesis.slug).is_file()
    assert sources_dir(thesis.slug).is_dir()
    assert artifacts_dir(thesis.slug).is_dir()
    assert {position.ticker for position in thesis.positions} == {"CCJ", "URA"}
    assert {item.kind for item in thesis.observables} == {"entry", "invalidation"}
    assert thesis.sources[0].url == "https://example.com/test-source"
    assert thesis.theme_tags == ["uranium", "nuclear-fuel"]
    assert load_inbox_claim("claim-new").triage_status == "approved"
    assert load_changelog(thesis.slug)[-1].action == "created_candidate"


def test_append_merge_adds_selected_fields_without_rewriting_core(isolated_data: Path) -> None:
    before = load_thesis("ai-power-bottleneck")
    save_inbox_claim(
        _claim(
            id="claim-merge",
            tickers=["VRT", {"ticker": "GEV", "direction": "short"}],
            theme_tags=["ai-capex", "grid-equipment"],
            suggested_observables=[
                {"kind": "invalidation", "description": "GEV backlog remains above the prior-year level"}
            ],
        )
    )
    thesis = append_merge(
        "claim-merge",
        MergeAppendRequest(
            target_thesis_slug="ai-power-bottleneck",
            tickers=[{"ticker": "GEV", "direction": "short"}],
            observables=[{"kind": "invalidation", "description": "GEV backlog remains above the prior-year level"}],
            append_source=True,
        ),
    )
    assert before.core_thesis in thesis.core_thesis
    assert "Power equipment remains the scarce asset for AI clusters." in thesis.core_thesis
    assert thesis.timeframe == before.timeframe
    gev = next(position for position in thesis.positions if position.ticker == "GEV")
    assert gev.direction == "short"
    assert any("GEV backlog" in item.description for item in thesis.observables)
    assert thesis.sources[-1].stance == "refines"
    assert thesis.sources[-1].url == "https://example.com/test-source"
    assert "grid-equipment" in thesis.theme_tags
    assert "ai-capex" in thesis.theme_tags
    assert load_inbox_claim("claim-merge").triage_status == "approved"
    assert load_changelog("ai-power-bottleneck")[-1].action == "merged_source"


def test_legacy_string_observables_still_load(isolated_data: Path) -> None:
    claim = InboxClaim.model_validate(
        {
            "id": "claim-legacy",
            "source_title": "Legacy",
            "author": "Desk",
            "source_type": "letter",
            "date": "2026-12-20",
            "market": "US Rates",
            "title": "Dot plot exit",
            "core_thesis": "TLT fails if the dots reprice higher.",
            "contrarian_view": "Duration can still rally.",
            "tickers": ["TLT"],
            "timeframe": "6-12 months",
            "suggested_observables": ["TLT exit if the Fed dot plot shifts higher"],
            "relationship": "new",
            "triage_status": "pending",
        }
    )
    assert claim.suggested_observables[0].kind == "invalidation"
    assert "dot plot" in claim.suggested_observables[0].description
    assert claim.tickers[0].ticker == "TLT"
    assert claim.tickers[0].direction == "long"
