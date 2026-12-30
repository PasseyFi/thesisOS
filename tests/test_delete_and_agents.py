"""Watching-thesis delete and the read-only agents catalog."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.storage import load_portfolio, thesis_exists


def test_delete_watching_thesis_and_refuse_active(isolated_data: Path) -> None:
    client = TestClient(app)
    watching = "uranium-term-contracting-deficit"
    active = "copper-structural-deficit"
    assert thesis_exists(watching)
    assert thesis_exists(active)

    refused = client.delete(f"/api/theses/{active}")
    assert refused.status_code == 400
    assert thesis_exists(active)

    deleted = client.delete(f"/api/theses/{watching}")
    assert deleted.status_code == 200
    assert deleted.json() == {"slug": watching, "deleted": True}
    assert thesis_exists(watching) is False
    missing = client.get(f"/api/theses/{watching}")
    assert missing.status_code == 404
    allocations = {row["thesis_slug"] for row in load_portfolio().model_dump()["allocations"]}
    assert watching not in allocations


def test_agents_catalog_lists_prompts_and_tools(isolated_data: Path) -> None:
    client = TestClient(app)
    response = client.get("/api/agents")
    assert response.status_code == 200
    agents = response.json()
    ids = [item["id"] for item in agents]
    assert ids == [
        "copilot",
        "analyst",
        "research",
        "red_team",
        "risk_pm",
        "watchtower",
        "thesis_chat",
        "workspace",
    ]
    names = {item["id"]: item["name"] for item in agents}
    assert names == {
        "copilot": "Copilot agent",
        "analyst": "Analyst agent",
        "research": "Research agent",
        "red_team": "Red team agent",
        "risk_pm": "Risk/PM agent",
        "watchtower": "Observables agent",
        "thesis_chat": "Interrogation agent",
        "workspace": "Chat thread agent",
    }
    copilot = next(item for item in agents if item["id"] == "copilot")
    assert "CIO Copilot" in copilot["prompt"]
    assert {tool["name"] for tool in copilot["tools"]} >= {
        "web_search",
        "get_ticker_snapshot",
        "get_financials",
        "get_pair_stats",
        "evaluate_driver_formula",
    }
    research = next(item for item in agents if item["id"] == "research")
    assert "Research agent" in research["prompt"]
    assert {tool["name"] for tool in research["tools"]} >= {
        "web_search",
        "get_ticker_snapshot",
        "get_pair_stats",
    }
    watchtower = next(item for item in agents if item["id"] == "watchtower")
    assert watchtower["tools"][0]["name"] == "evaluate_price_rule"
    analyst = next(item for item in agents if item["id"] == "analyst")
    assert analyst["tools"] == []
    assert "Analyst agent" in analyst["prompt"]
