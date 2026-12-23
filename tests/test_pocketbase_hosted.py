"""PocketBase storage adapter and auth-refresh unit tests with a fake HTTP client."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi import HTTPException

from backend.auth import verify_access_token
from backend.models import ChangelogEntry, Thesis
from backend.pb_bootstrap import bootstrap_pocketbase
from backend.storage_file import StorageError
from backend.storage_pocketbase import PocketBaseStorage


def _match(record: dict[str, Any], expr: str) -> bool:
    if not expr:
        return True
    for part in expr.split("&&"):
        key, _, raw = part.partition("=")
        value = raw.strip().strip('"')
        if str(record.get(key.strip()) or "") != value:
            return False
    return True


class FakePocketBaseClient:
    def __init__(self) -> None:
        self.base_url = "http://pocketbase.test"
        self.collections: dict[str, dict[str, Any]] = {
            "users": {
                "id": "col-users",
                "name": "users",
                "type": "auth",
                "createRule": None,
                "fields": [
                    {"name": "id", "type": "text"},
                    {"name": "email", "type": "email"},
                ],
            }
        }
        self.records: dict[str, list[dict[str, Any]]] = {"users": []}
        self._seq = 0

    def close(self) -> None:
        return None

    def health(self) -> bool:
        return True

    def authenticate_admin(self) -> str:
        return "admin-token"

    def auth_refresh(self, user_token: str) -> dict[str, Any]:
        token = user_token.removeprefix("Bearer ").strip()
        if token != "pb-user-token":
            raise StorageError("Invalid or expired session")
        return {"token": token, "record": {"id": "userpb000000001", "email": "cio@example.com"}}

    def _next_id(self) -> str:
        self._seq += 1
        return f"rec{self._seq:012d}"

    def get_collection(self, name: str) -> dict[str, Any] | None:
        collection = self.collections.get(name)
        return dict(collection) if collection else None

    def create_collection(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload["name"])
        stored = dict(payload)
        stored["id"] = f"col-{name}"
        self.collections[name] = stored
        self.records.setdefault(name, [])
        return stored

    def update_collection(self, collection_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        for collection in self.collections.values():
            if collection["id"] == collection_id:
                collection.update(payload)
                return collection
        raise StorageError(f"Unknown collection {collection_id}")

    def list_records(self, collection: str, *, filter_expr: str = "", per_page: int = 200) -> list[dict[str, Any]]:
        del per_page
        return [dict(item) for item in self.records.get(collection, []) if _match(item, filter_expr)]

    def first_record(self, collection: str, filter_expr: str) -> dict[str, Any] | None:
        items = self.list_records(collection, filter_expr=filter_expr)
        return items[0] if items else None

    def get_record(self, collection: str, record_id: str) -> dict[str, Any]:
        for item in self.records.get(collection, []):
            if item["id"] == record_id:
                return dict(item)
        raise StorageError(f"Missing record {record_id}")

    def create_record(self, collection: str, payload: dict[str, Any]) -> dict[str, Any]:
        stored = dict(payload)
        stored["id"] = stored.get("id") or self._next_id()
        stored.setdefault("created", "2026-12-23T00:00:00Z")
        self.records.setdefault(collection, []).append(stored)
        return dict(stored)

    def update_record(self, collection: str, record_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        for item in self.records.get(collection, []):
            if item["id"] == record_id:
                item.update(payload)
                return dict(item)
        raise StorageError(f"Missing record {record_id}")


def _sample_thesis(slug: str = "ai-power-bottleneck") -> Thesis:
    return Thesis.model_validate(
        {
            "slug": slug,
            "title": "AI power bottleneck",
            "market": "AI / Utilities",
            "theme_tags": ["ai-capex", "power-generation"],
            "status": "active",
            "stance": "bull",
            "timeframe": "6-12 months",
            "created_at": "2026-12-01T00:00:00Z",
            "updated_at": "2026-12-01T00:00:00Z",
            "positions": [],
            "core_thesis": "Interconnects gate cluster delivery.",
            "contrarian_view": "Supply response arrives faster.",
            "observables": [],
            "visibility": "public",
        }
    )


def test_pocketbase_storage_roundtrip() -> None:
    client = FakePocketBaseClient()
    client.create_record(
        "users",
        {
            "id": "userpb000000001",
            "email": "cio@example.com",
            "handle": "cio",
            "display_name": "CIO",
            "portfolio_public": False,
            "free_runs_used": 0,
            "free_runs_limit": 10,
            "settings": {},
            "portfolio": {"cash_pct": 100.0, "allocations": [], "updated_at": ""},
        },
    )
    client.create_record(
        "users",
        {
            "id": "showcasepb00001",
            "email": "showcase@thesisos.local",
            "handle": "showcase",
            "display_name": "Showcase Fund",
            "portfolio_public": True,
            "free_runs_used": 0,
            "free_runs_limit": 10,
            "settings": {},
            "portfolio": {"cash_pct": 100.0, "allocations": [], "updated_at": ""},
        },
    )
    for name in ("theses", "changelog", "inbox_claims", "routines"):
        client.create_collection({"name": name, "type": "base", "fields": []})

    store = PocketBaseStorage(client)  # type: ignore[arg-type]
    thesis = _sample_thesis()
    store.save_thesis("userpb000000001", thesis)
    loaded = store.load_thesis("userpb000000001", thesis.slug)
    assert loaded.slug == thesis.slug
    assert loaded.core_thesis == thesis.core_thesis

    store.append_changelog(
        "userpb000000001",
        thesis.slug,
        ChangelogEntry(ts="2026-12-23T00:00:00Z", actor="cio", action="fork", summary="Forked"),
    )
    entries = store.load_changelog("userpb000000001", thesis.slug)
    assert len(entries) == 1
    assert entries[0].action == "fork"

    store.save_thesis("showcasepb00001", thesis)
    found = store.find_public_thesis(thesis.slug)
    assert found is not None
    assert found[0] == "showcasepb00001"

    profile = store.increment_free_runs("userpb000000001")
    assert profile.free_runs_used == 1


def test_pocketbase_bootstrap_is_idempotent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "pocketbase")
    monkeypatch.setattr("backend.showcase.seed_showcase_data", lambda: None)
    client = FakePocketBaseClient()
    first = bootstrap_pocketbase(client)  # type: ignore[arg-type]
    second = bootstrap_pocketbase(client)  # type: ignore[arg-type]
    assert first
    assert first == second
    users = client.get_collection("users")
    assert users is not None
    field_names = {field["name"] for field in users["fields"]}
    assert {"handle", "portfolio_public", "free_runs_used", "free_runs_limit", "settings"} <= field_names
    for name in ("theses", "changelog", "inbox_claims", "routines"):
        assert client.get_collection(name) is not None
    showcase = client.first_record("users", 'handle="showcase"')
    assert showcase is not None
    assert showcase["portfolio_public"] is True


def test_auth_refresh_accepts_pocketbase_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "pocketbase")
    monkeypatch.setenv("HOSTED_MODE", "true")
    monkeypatch.setenv("THESISOS_TEST_AUTH", "false")
    monkeypatch.setattr("backend.pb_client.PocketBaseClient", FakePocketBaseClient)
    user = verify_access_token("pb-user-token")
    assert user.id == "userpb000000001"
    assert user.email == "cio@example.com"
    assert user.signed_in is True


def test_lifespan_bootstraps_pocketbase_before_layout() -> None:
    import inspect

    from backend import main

    source = inspect.getsource(main.lifespan)
    assert source.index("bootstrap_pocketbase") < source.index("ensure_layout")


def test_showcase_lookup_falls_back_to_email() -> None:
    client = FakePocketBaseClient()
    client.create_record(
        "users",
        {
            "id": "showcasepb00001",
            "email": "showcase@thesisos.local",
            "handle": "showcase",
            "display_name": "Showcase Fund",
            "portfolio_public": True,
            "free_runs_used": 0,
            "free_runs_limit": 10,
            "settings": {},
            "portfolio": {"cash_pct": 100.0, "allocations": [], "updated_at": ""},
        },
    )

    original = client.first_record

    def first_record(collection: str, filter_expr: str) -> dict[str, Any] | None:
        if "handle=" in filter_expr:
            raise StorageError("PocketBase GET /api/collections/users/records failed: missing handle field")
        return original(collection, filter_expr)

    client.first_record = first_record  # type: ignore[method-assign]
    store = PocketBaseStorage(client)  # type: ignore[arg-type]
    assert store.showcase_user_id() == "showcasepb00001"


def test_auth_refresh_rejects_bad_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("STORAGE_BACKEND", "pocketbase")
    monkeypatch.setenv("HOSTED_MODE", "true")
    monkeypatch.setenv("THESISOS_TEST_AUTH", "false")
    monkeypatch.setattr("backend.pb_client.PocketBaseClient", FakePocketBaseClient)
    with pytest.raises(HTTPException) as exc:
        verify_access_token("expired")
    assert exc.value.status_code == 401
