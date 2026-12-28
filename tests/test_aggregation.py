"""Extracted-thesis aggregation and CIO triage of aggregated claims."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.desks.analyst import aggregate_extracted_claims, create_thesis_from_aggregated_claim
from backend.main import app
from backend.models import InboxClaim
from backend.storage import (
    list_inbox_claims,
    load_aggregation_book,
    load_changelog,
    save_inbox_claim,
    thesis_exists,
)


def _claim(**overrides: object) -> InboxClaim:
    payload = {
        "id": "claim-ai-1",
        "source_title": "Podcast A",
        "author": "Host",
        "source_type": "podcast",
        "date": "2026-12-20",
        "url": "https://example.com/podcast-a",
        "market": "AI / Utilities",
        "title": "Interconnect queues still bind GPU clusters",
        "core_thesis": "Switchgear and interconnects remain the scarce asset for AI clusters.",
        "contrarian_view": "Behind-the-meter gas can loosen the queue faster than expected.",
        "tickers": [{"ticker": "VRT", "direction": "long"}, {"ticker": "ETN", "direction": "long"}],
        "timeframe": "6-12 months",
        "theme_tags": ["ai-capex", "data-center-infrastructure"],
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


def _clear_pending_inbox() -> None:
    for claim in list_inbox_claims():
        if claim.triage_status == "pending":
            save_inbox_claim(claim.model_copy(update={"triage_status": "discarded"}))


def test_aggregation_requires_pending_extracts(isolated_data: Path) -> None:
    _clear_pending_inbox()
    client = TestClient(app)
    empty = client.get("/api/aggregation")
    assert empty.status_code == 200
    assert empty.json()["claims"] == []

    failed = client.post("/api/aggregation/run")
    assert failed.status_code == 400


def test_demo_aggregation_merges_related_extracts(isolated_data: Path) -> None:
    _clear_pending_inbox()
    save_inbox_claim(_claim())
    save_inbox_claim(
        _claim(
            id="claim-ai-2",
            source_title="Letter B",
            source_type="letter",
            url="https://example.com/letter-b",
            title="Power equipment backlogs still set the AI clock",
            core_thesis="Electrical OEMs with spare capacity keep pricing power while clusters wait on gear.",
            tickers=[{"ticker": "ETN", "direction": "long"}, {"ticker": "CEG", "direction": "long"}],
            theme_tags=["ai-capex", "power-generation"],
        )
    )
    save_inbox_claim(
        _claim(
            id="claim-cu-1",
            source_title="Copper note",
            market="Commodities",
            title="Copper concentrate tightness persists",
            core_thesis="Mine supply is lagging grid and data-center copper demand.",
            tickers=[{"ticker": "FCX", "direction": "long"}],
            theme_tags=["copper"],
            suggested_observables=[
                {"kind": "entry", "description": "Treatment charges stay compressed"},
                {"kind": "invalidation", "description": "FCX breaks the concentrate thesis"},
            ],
        )
    )

    result = aggregate_extracted_claims()
    assert result.execution.mode == "demo"
    assert result.book.overview is not None
    assert result.book.overview.summary
    assert result.book.overview.source_count == 3
    assert result.book.claims
    merged = [claim for claim in result.book.claims if len(claim.source_claim_ids) > 1]
    assert merged
    assert {"VRT", "ETN", "CEG"} <= {item.ticker for item in merged[0].tickers}
    assert "https://example.com/podcast-a" in merged[0].url
    assert "https://example.com/letter-b" in merged[0].url
    stored = load_aggregation_book()
    assert stored.overview is not None
    assert len(stored.claims) == len(result.book.claims)

    thesis = create_thesis_from_aggregated_claim(merged[0].id)
    assert thesis_exists(thesis.slug)
    assert {position.ticker for position in thesis.positions} >= {"VRT", "ETN"}
    assert load_changelog(thesis.slug)[-1].action == "created_candidate"
    reloaded = load_aggregation_book()
    approved = next(claim for claim in reloaded.claims if claim.id == merged[0].id)
    assert approved.triage_status == "approved"


def test_aggregation_routes_create_and_discard(isolated_data: Path) -> None:
    _clear_pending_inbox()
    save_inbox_claim(_claim(id="claim-route-1"))
    client = TestClient(app)
    ran = client.post("/api/aggregation/run")
    assert ran.status_code == 200
    book = ran.json()["book"]
    assert book["overview"]["summary"]
    claim_id = book["claims"][0]["id"]

    created = client.post(f"/api/aggregation/{claim_id}/create")
    assert created.status_code == 200
    assert created.json()["slug"]

    discarded_run = client.post("/api/aggregation/run")
    assert discarded_run.status_code == 200
    next_id = discarded_run.json()["book"]["claims"][0]["id"]
    discarded = client.post(f"/api/aggregation/{next_id}/discard")
    assert discarded.status_code == 200
    assert discarded.json()["triage_status"] == "discarded"
