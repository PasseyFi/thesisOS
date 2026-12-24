"""Chat workspaces: default workspace, create, and demo-mode replies."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from backend.main import app
from backend.storage import load_workspace_messages, workspace_json_path


def test_default_workspace_and_demo_chat(isolated_data: Path) -> None:
    client = TestClient(app)
    listed = client.get("/api/workspaces")
    assert listed.status_code == 200
    rows = listed.json()
    assert rows[0]["slug"] == "default"
    assert rows[0]["is_default"] is True
    assert workspace_json_path("default").is_file()

    created = client.post("/api/workspaces", json={"title": "Rates scratchpad"})
    assert created.status_code == 200
    assert created.json()["slug"] == "rates-scratchpad"

    empty = client.post("/api/workspaces/default/chat", json={"message": "   "})
    assert empty.status_code == 400

    chat = client.post("/api/workspaces/default/chat", json={"message": "What is duration risk?"})
    assert chat.status_code == 200
    payload = chat.json()
    assert payload["mode"] == "demo"
    assert "What is duration risk?" in payload["reply"]
    assert payload["messages"][-1]["role"] == "assistant"

    detail = client.get("/api/workspaces/default")
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 2
    assert load_workspace_messages("default")[0].content == "What is duration risk?"

    missing = client.get("/api/workspaces/does-not-exist")
    assert missing.status_code == 404
