"""LLM drafts often return key facts as plain strings."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import IcExpressionDraft, IcRiskDraft, KeyFact, ThesisDraftRequest
from backend.storage import load_thesis


def test_ic_expression_accepts_string_key_facts() -> None:
    draft = IcExpressionDraft.model_validate(
        {
            "core_thesis": "Long duration rallies if growth scare persists.",
            "key_facts": [
                "TLT trades at $79.89 (-5.1% over six months) as duration convexity returns.",
                "IEF trades at $90.75 after a 1.2% drop toward 4% yields.",
            ],
            "expression_strategy": "Stay directional in long TLT until the curve re-steepens.",
            "positions": ["TLT", {"ticker": "IEF", "direction": "long", "role": "belly"}],
            "catalysts": ["Next FOMC dots"],
            "stance": "bullish",
            "thesis_chart": "US10Y",
        }
    )
    assert all(isinstance(fact, KeyFact) for fact in draft.key_facts)
    assert draft.key_facts[0].claim.startswith("TLT trades")
    assert draft.positions[0].ticker == "TLT"
    assert draft.catalysts[0].event == "Next FOMC dots"
    assert draft.stance == "bull"
    assert draft.expression_strategy.structure == "directional"
    assert draft.thesis_chart is not None
    assert draft.thesis_chart.formula == "US10Y"


def test_ic_risk_accepts_string_observables() -> None:
    draft = IcRiskDraft.model_validate(
        {
            "contrarian_view": "Growth scare fades.\nPositioning is crowded.\nInflation reaccelerates.",
            "observables": [
                "TLT closes below the invalidation level for 3 sessions",
                {"description": "Fed dots turn hawkish", "kind": "invalidation"},
            ],
        }
    )
    assert len(draft.observables) == 2
    assert draft.observables[0].kind == "invalidation"
    assert draft.observables[1].description == "Fed dots turn hawkish"


def test_personal_thesis_is_private_and_can_move_to_active(isolated_data: Path) -> None:
    client = TestClient(app)
    created = client.post(
        "/api/theses/draft",
        json=ThesisDraftRequest(
            title="Personal Copper Tightness",
            market="Commodities",
            core_thesis="Mine supply still lags concentrate demand.",
            tickers=["FCX"],
            theme_tags=["copper"],
        ).model_dump(),
    )
    assert created.status_code == 200
    thesis = created.json()
    assert thesis["visibility"] == "private"
    assert thesis["status"] == "watching"
    assert thesis["slug"].startswith("personal-copper-tightness-")
    assert thesis["slug"] != "personal-copper-tightness"
    hidden = client.get(f"/api/theses/{thesis['slug']}/dossier")
    assert hidden.status_code == 404

    moved = client.patch(f"/api/theses/{thesis['slug']}", json={"status": "active"})
    assert moved.status_code == 200
    assert moved.json()["status"] == "active"
    stored = load_thesis(thesis["slug"])
    assert stored.status == "active"
    assert stored.visibility == "private"
