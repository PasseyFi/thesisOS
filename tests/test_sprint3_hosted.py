"""Sprint 3: hosted auth, quota, showcase privacy, and cross-user forks."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.models import ExecutionMeta, IngestResult, WatchtowerReport
from backend.storage import as_user, load_profile, load_thesis, save_profile
USER_A = "11111111-1111-4111-8111-111111111111"
USER_B = "22222222-2222-4222-8222-222222222222"


@pytest.fixture
def hosted_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("HOSTED_MODE", "true")
    monkeypatch.setenv("STORAGE_BACKEND", "memory")
    monkeypatch.setenv("THESISOS_TEST_AUTH", "true")
    monkeypatch.setenv("PLATFORM_OPENROUTER_API_KEY", "sk-or-platform-test")
    monkeypatch.setenv("DEMO_MODE", "true")
    from backend.storage import reset_storage_backend

    reset_storage_backend()
    with TestClient(app) as client:
        yield client


def _auth(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer test:{user_id}"}


def test_file_backend_stays_default_for_local_oss(isolated_data, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("HOSTED_MODE", "false")
    monkeypatch.setenv("STORAGE_BACKEND", "file")
    client = TestClient(app)
    me = client.get("/api/me")
    assert me.status_code == 200
    payload = me.json()
    assert payload["hosted_mode"] is False
    assert payload["user"]["user_id"] == "local"
    theses = client.get("/api/theses")
    assert theses.status_code == 200
    slugs = {item["slug"] for item in theses.json()}
    assert "ai-power-bottleneck" in slugs


def test_showcase_and_private_portfolio_privacy(hosted_client: TestClient) -> None:
    showcase = hosted_client.get("/api/public/portfolio/showcase")
    assert showcase.status_code == 200
    body = showcase.json()
    assert body["handle"] == "showcase"
    slugs = {item["slug"] for item in body["theses"]}
    assert "ai-power-bottleneck" in slugs
    assert "copper-structural-deficit" in slugs

    signed_out = hosted_client.get("/api/me")
    assert signed_out.status_code == 200
    assert signed_out.json()["hosted_mode"] is True
    assert signed_out.json()["user"] is None

    hosted_client.get("/api/theses", headers=_auth(USER_A))
    patched = hosted_client.patch(
        "/api/me",
        headers=_auth(USER_A),
        json={"handle": "alice-book", "portfolio_public": False},
    )
    assert patched.status_code == 200
    hidden = hosted_client.get("/api/public/portfolio/alice-book")
    assert hidden.status_code == 404

    published = hosted_client.patch(
        "/api/me",
        headers=_auth(USER_A),
        json={"portfolio_public": True},
    )
    assert published.status_code == 200
    visible = hosted_client.get("/api/public/portfolio/alice-book")
    assert visible.status_code == 200
    assert visible.json()["handle"] == "alice-book"


def test_handle_is_stored_lowercase_and_returned_on_me(hosted_client: TestClient) -> None:
    hosted_client.get("/api/theses", headers=_auth(USER_A))
    patched = hosted_client.patch(
        "/api/me",
        headers=_auth(USER_A),
        json={"handle": "Alice-Book"},
    )
    assert patched.status_code == 200
    assert patched.json()["handle"] == "alice-book"
    assert patched.json()["display_name"] == "alice-book"
    me = hosted_client.get("/api/me", headers=_auth(USER_A))
    assert me.status_code == 200
    assert me.json()["user"]["handle"] == "alice-book"
    assert "email" in me.json()


def test_fork_across_users_from_showcase(hosted_client: TestClient) -> None:
    blocked = hosted_client.post("/api/theses/ai-power-bottleneck/fork")
    assert blocked.status_code == 401

    forked = hosted_client.post("/api/theses/ai-power-bottleneck/fork", headers=_auth(USER_A))
    assert forked.status_code == 200
    payload = forked.json()
    assert payload["forked_from"] == "ai-power-bottleneck"
    assert payload["slug"].startswith("ai-power-bottleneck-fork-")
    assert all(position["size_pct"] == 0.0 for position in payload["positions"])

    book_a = hosted_client.get("/api/theses", headers=_auth(USER_A)).json()
    assert any(item["slug"] == payload["slug"] for item in book_a)

    book_b = hosted_client.get("/api/theses", headers=_auth(USER_B)).json()
    assert all(item["slug"] != payload["slug"] for item in book_b)

    with as_user("00000000-0000-4000-8000-000000000001"):
        source = load_thesis("ai-power-bottleneck")
    assert source.slug == "ai-power-bottleneck"
    assert source.forked_from is None


def test_hosted_quota_increments_and_returns_402(hosted_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_ingest(text: str, meta: object) -> IngestResult:
        del text, meta
        return IngestResult(claims=[], execution=ExecutionMeta(model="demo", latency_ms=1, mode="demo"))

    monkeypatch.setattr("backend.routes.inbox.ingest_source", fake_ingest)

    first = hosted_client.post(
        "/api/ingest",
        headers=_auth(USER_A),
            json={
                "text": "Grid queues still gate AI clusters.",
                "meta": {"title": "Note", "source_type": "letter", "date": "2026-12-23"},
            },
    )
    assert first.status_code == 200
    me = hosted_client.get("/api/me", headers=_auth(USER_A)).json()
    assert me["free_runs_used"] == 1
    assert me["free_runs_limit"] == 10

    profile = load_profile(USER_A)
    save_profile(profile.model_copy(update={"free_runs_used": 10}))
    exhausted = hosted_client.post(
        "/api/ingest",
        headers=_auth(USER_A),
            json={"text": "Another note.", "meta": {"title": "Note", "source_type": "letter", "date": "2026-12-23"}},
    )
    assert exhausted.status_code == 402
    assert exhausted.json() == {
        "error": "free_quota_exhausted",
        "message": "You've used your 10 free AI runs. Add your own OpenRouter API key in Settings to continue.",
    }


def test_personal_key_skips_quota(hosted_client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fake_watchtower(thesis):
        return WatchtowerReport(thesis_slug=thesis.slug, observables=thesis.observables, alert=False, alert_summary="")

    monkeypatch.setattr("backend.routes.theses.interrogate_thesis", fake_watchtower)
    hosted_client.get("/api/theses", headers=_auth(USER_A))
    hosted_client.post("/api/theses/ai-power-bottleneck/fork", headers=_auth(USER_A))
    book = hosted_client.get("/api/theses", headers=_auth(USER_A)).json()
    slug = next(item["slug"] for item in book if item.get("forked_from") == "ai-power-bottleneck")

    saved = hosted_client.put(
        "/api/settings",
        headers=_auth(USER_A),
        json={"provider": "openrouter", "api_key": "sk-or-user-key", "model": "openrouter/anthropic/claude-sonnet-4"},
    )
    assert saved.status_code == 200
    profile = load_profile(USER_A)
    save_profile(profile.model_copy(update={"free_runs_used": 10}))

    ran = hosted_client.post(f"/api/theses/{slug}/watchtower", headers=_auth(USER_A))
    assert ran.status_code == 200
    assert load_profile(USER_A).free_runs_used == 10


def test_public_thesis_library_lists_showcase(hosted_client: TestClient) -> None:
    response = hosted_client.get("/api/public/theses?limit=12")
    assert response.status_code == 200
    rows = response.json()
    slugs = {item["slug"] for item in rows}
    assert "ai-power-bottleneck" in slugs
    assert all(item["handle"] for item in rows)
    assert all("core_thesis" in item for item in rows)


def test_hosted_workspaces_are_private_and_chat_requires_sign_in(hosted_client: TestClient) -> None:
    signed_out = hosted_client.get("/api/workspaces")
    assert signed_out.status_code == 200
    assert signed_out.json()[0]["slug"] == "default"

    blocked = hosted_client.post("/api/workspaces", json={"title": "Secret desk"})
    assert blocked.status_code == 401

    created = hosted_client.post("/api/workspaces", headers=_auth(USER_A), json={"title": "Alice notes"})
    assert created.status_code == 200
    assert created.json()["slug"] == "alice-notes"

    other = hosted_client.get("/api/workspaces", headers=_auth(USER_B))
    assert other.status_code == 200
    slugs = {item["slug"] for item in other.json()}
    assert "alice-notes" not in slugs
    assert "default" in slugs

    chat_blocked = hosted_client.post("/api/workspaces/default/chat", json={"message": "hello"})
    assert chat_blocked.status_code == 401


def test_same_title_gets_unique_slugs_across_users(hosted_client: TestClient) -> None:
    payload = {
        "title": "Shared Duration Rally",
        "market": "Rates",
        "core_thesis": "Real yields peak and duration outperforms.",
        "tickers": ["TLT"],
    }
    first = hosted_client.post("/api/theses/draft", headers=_auth(USER_A), json=payload)
    second = hosted_client.post("/api/theses/draft", headers=_auth(USER_B), json=payload)
    assert first.status_code == 200
    assert second.status_code == 200
    slug_a = first.json()["slug"]
    slug_b = second.json()["slug"]
    assert slug_a != slug_b
    assert slug_a.startswith("shared-duration-rally-")
    assert slug_b.startswith("shared-duration-rally-")


def test_public_export_html_works_for_another_users_thesis(hosted_client: TestClient) -> None:
    created = hosted_client.post(
        "/api/theses/draft",
        headers=_auth(USER_A),
        json={
            "title": "Public Copper Squeeze",
            "market": "Commodities",
            "core_thesis": "Concentrate tightness persists.",
            "tickers": ["FCX"],
        },
    )
    assert created.status_code == 200
    slug = created.json()["slug"]
    published = hosted_client.patch(
        f"/api/theses/{slug}",
        headers=_auth(USER_A),
        json={"visibility": "public"},
    )
    assert published.status_code == 200

    signed_out = hosted_client.get(f"/api/theses/{slug}/export-html")
    assert signed_out.status_code == 200
    assert "text/html" in signed_out.headers["content-type"]
    assert "Public Copper Squeeze" in signed_out.text

    other_user = hosted_client.get(f"/api/theses/{slug}/export-html", headers=_auth(USER_B))
    assert other_user.status_code == 200
    assert "Public Copper Squeeze" in other_user.text


def test_size_requires_sign_in_and_owned_thesis(hosted_client: TestClient) -> None:
    created = hosted_client.post(
        "/api/theses/draft",
        headers=_auth(USER_A),
        json={
            "title": "Owned Size Gate",
            "market": "Commodities",
            "core_thesis": "Only the owner may size this book.",
            "tickers": ["FCX"],
        },
    )
    assert created.status_code == 200
    slug = created.json()["slug"]
    published = hosted_client.patch(
        f"/api/theses/{slug}",
        headers=_auth(USER_A),
        json={"visibility": "public"},
    )
    assert published.status_code == 200
    payload = {
        "positions": [
            {
                "ticker": "FCX",
                "direction": "long",
                "size_pct": 5.0,
                "role": "primary",
                "entry_price": None,
                "invalidation_price": None,
            }
        ]
    }

    signed_out = hosted_client.post(f"/api/theses/{slug}/size", json=payload)
    assert signed_out.status_code == 401

    other_user = hosted_client.post(f"/api/theses/{slug}/size", headers=_auth(USER_B), json=payload)
    assert other_user.status_code == 404

    owned = hosted_client.post(f"/api/theses/{slug}/size", headers=_auth(USER_A), json=payload)
    assert owned.status_code == 200
    assert owned.json()["positions"][0]["size_pct"] == 5.0


def test_empty_hosted_book_risk_returns_immediately(hosted_client: TestClient) -> None:
    hosted_client.get("/api/me", headers=_auth(USER_A))
    risk = hosted_client.get("/api/portfolio/risk", headers=_auth(USER_A))
    assert risk.status_code == 200
    payload = risk.json()
    assert payload["positions"] == []
    assert payload["cash_pct"] == 100.0
    assert "No tickers" in " ".join(payload["warnings"])
