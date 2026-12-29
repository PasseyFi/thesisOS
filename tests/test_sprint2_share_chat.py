"""Sprint 2: public dossier fork, scoped chat, and HTML export."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.models import ChatResponse, Thesis
from backend.storage import load_changelog, load_thesis, thesis_exists
from backend.tools.registry import ToolRegistry


def test_fork_creates_zero_size_watching_workspace(isolated_data: Path) -> None:
    client = TestClient(app)
    source = load_thesis("ai-power-bottleneck")
    assert any(position.size_pct > 0 for position in source.positions)

    response = client.post("/api/theses/ai-power-bottleneck/fork")
    assert response.status_code == 200
    forked = Thesis.model_validate(response.json())
    assert forked.slug.startswith("ai-power-bottleneck-fork-")
    assert forked.slug != source.slug
    assert forked.forked_from == "ai-power-bottleneck"
    assert forked.status == "watching"
    assert forked.visibility == "private"
    assert forked.locked is False
    assert all(position.size_pct == 0.0 for position in forked.positions)
    assert thesis_exists(forked.slug)
    stored = load_thesis(forked.slug)
    assert stored.forked_from == "ai-power-bottleneck"
    actions = [entry.action for entry in load_changelog(forked.slug)]
    assert "forked_thesis" in actions
    original = load_thesis("ai-power-bottleneck")
    assert original.positions[0].size_pct == source.positions[0].size_pct


def test_public_dossier_and_private_visibility(isolated_data: Path) -> None:
    client = TestClient(app)
    public = client.get("/api/theses/ai-power-bottleneck/dossier")
    assert public.status_code == 200
    payload = public.json()
    assert payload["thesis"]["slug"] == "ai-power-bottleneck"
    assert payload["thesis"]["visibility"] == "public"
    assert "charts" in payload
    assert "changelog" in payload

    patched = client.patch("/api/theses/ai-power-bottleneck", json={"visibility": "private"})
    assert patched.status_code == 200
    assert patched.json()["visibility"] == "private"
    hidden = client.get("/api/theses/ai-power-bottleneck/dossier")
    assert hidden.status_code == 404
    workspace = client.get("/api/theses/ai-power-bottleneck")
    assert workspace.status_code == 200


def test_export_html_matches_publication_layout(isolated_data: Path) -> None:
    client = TestClient(app)
    export = client.get("/api/theses/ai-power-bottleneck/export-html")
    assert export.status_code == 200
    assert "text/html" in export.headers["content-type"]
    html = export.text
    assert "PasseyFi · Public Thesis" in html
    assert "PasseyFi · Public Dossier" not in html
    assert "Core thesis" in html
    assert "Legs, rebased to 100" in html
    assert "Expression &amp; hedge" in html
    assert "Portfolio expression" in html
    assert "Book impact" not in html
    assert "book-impact" not in html
    assert "Catalyst calendar" in html
    assert "Decision changelog" not in html
    assert "52w range" not in html
    assert ">Size<" not in html
    assert "Direction" in html
    assert "Volatility" in html
    assert "Last update" in html
    assert "Geist" in html
    assert "theme-toggle" in html
    assert "thesisos-theme" in html
    assert "/static/dossier-charts.js" in html
    assert "thesis-charts" in html
    assert "max-width: 64rem" in html
    assert "padding: 32px 32px 64px" in html
    assert "border-left: 2px solid var(--accent)" in html
    assert "--accent: #60a5fa" in html
    assert ".metrics .mono { color: var(--accent); }" in html
    core_at = html.index("Core thesis")
    expression_at = html.index("Expression &amp; hedge")
    invalidation_at = html.index("Thesis invalidation")
    observables_at = html.index(">Observables<")
    catalysts_at = html.index("Catalyst calendar")
    facts_at = html.index("Key facts")
    assert core_at < invalidation_at < expression_at < observables_at < catalysts_at < facts_at
    assert "Bear case" not in html
    assert "pre-mortem" not in html.lower()


def test_chat_demo_mode_returns_tool_traces(isolated_data: Path, monkeypatch) -> None:
    registry = ToolRegistry()

    def fake_call(name: str, args: dict[str, object] | None = None) -> object:
        payload = args or {}
        if name == "get_ticker_snapshot":
            ticker = str(payload.get("ticker") or "VRT")
            return {
                "ticker": ticker,
                "price": 100.0,
                "return_6m_pct": 4.2,
                "high_52w": 120.0,
                "low_52w": 80.0,
            }
        return []

    monkeypatch.setattr(registry, "call_tool", fake_call)
    monkeypatch.setattr("backend.thesis_chat.get_registry", lambda: registry)

    client = TestClient(app)
    response = client.post(
        "/api/theses/ai-power-bottleneck/chat",
        json={"message": "Explain each ticker & hedge leg", "history": []},
    )
    assert response.status_code == 200
    payload = ChatResponse.model_validate(response.json())
    assert payload.mode == "demo"
    assert payload.model == "demo"
    assert payload.reply
    assert payload.tool_calls
    assert all(call.tool and call.summary for call in payload.tool_calls)
    assert any(call.tool == "get_ticker_snapshot" for call in payload.tool_calls)


def test_chat_insight_saves_source_without_touching_observables(isolated_data: Path) -> None:
    client = TestClient(app)
    before = load_thesis("ai-power-bottleneck")
    response = client.post(
        "/api/theses/ai-power-bottleneck/chat-insight",
        json={"summary": "Hedge leg still offsets SPY beta; keep invalidation locked."},
    )
    assert response.status_code == 200
    updated = Thesis.model_validate(response.json())
    assert len(updated.sources) == len(before.sources) + 1
    assert updated.observables == before.observables
    actions = [entry.action for entry in load_changelog("ai-power-bottleneck")]
    assert "chat_insight_saved" in actions
