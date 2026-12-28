"""Idempotent PocketBase collection bootstrap and showcase seed."""

from __future__ import annotations

import time
from typing import Any

from backend.config import SHOWCASE_HANDLE, storage_backend
from backend.pb_client import PocketBaseClient, pb_quote
from backend.storage_file import StorageError

USER_FIELDS: list[dict[str, Any]] = [
    {"name": "handle", "type": "text"},
    {"name": "display_name", "type": "text"},
    {"name": "portfolio_public", "type": "bool"},
    {"name": "free_runs_used", "type": "number"},
    {"name": "free_runs_limit", "type": "number"},
    {"name": "settings", "type": "json", "maxSize": 2_000_000},
    {"name": "portfolio", "type": "json", "maxSize": 2_000_000},
]

BASE_COLLECTIONS: dict[str, list[dict[str, Any]]] = {
    "theses": [
        {"name": "user_id", "type": "text", "required": True},
        {"name": "slug", "type": "text", "required": True},
        {"name": "visibility", "type": "text"},
        {"name": "forked_from", "type": "text"},
        {"name": "data", "type": "json", "required": True, "maxSize": 2_000_000},
        {"name": "sources", "type": "json", "maxSize": 2_000_000},
        {"name": "artifacts", "type": "json", "maxSize": 2_000_000},
    ],
    "changelog": [
        {"name": "user_id", "type": "text", "required": True},
        {"name": "thesis_slug", "type": "text", "required": True},
        {"name": "ts", "type": "text", "required": True},
        {"name": "actor", "type": "text", "required": True},
        {"name": "action", "type": "text", "required": True},
        {"name": "summary", "type": "text", "required": True},
    ],
    "inbox_claims": [
        {"name": "user_id", "type": "text", "required": True},
        {"name": "claim_id", "type": "text", "required": True},
        {"name": "data", "type": "json", "required": True, "maxSize": 2_000_000},
    ],
    "aggregations": [
        {"name": "user_id", "type": "text", "required": True},
        {"name": "data", "type": "json", "required": True, "maxSize": 2_000_000},
    ],
    "routines": [
        {"name": "user_id", "type": "text", "required": True},
        {"name": "routine_id", "type": "text", "required": True},
        {"name": "data", "type": "json", "required": True, "maxSize": 2_000_000},
    ],
    "workspaces": [
        {"name": "user_id", "type": "text", "required": True},
        {"name": "slug", "type": "text", "required": True},
        {"name": "data", "type": "json", "required": True, "maxSize": 2_000_000},
        {"name": "messages", "type": "json", "maxSize": 2_000_000},
    ],
}

COLLECTION_INDEXES: dict[str, list[str]] = {
    "theses": ["CREATE UNIQUE INDEX idx_theses_user_slug ON theses (user_id, slug)"],
    "inbox_claims": ["CREATE UNIQUE INDEX idx_inbox_user_claim ON inbox_claims (user_id, claim_id)"],
    "aggregations": ["CREATE UNIQUE INDEX idx_aggregations_user ON aggregations (user_id)"],
    "routines": ["CREATE UNIQUE INDEX idx_routines_user_routine ON routines (user_id, routine_id)"],
    "workspaces": ["CREATE UNIQUE INDEX idx_workspaces_user_slug ON workspaces (user_id, slug)"],
}


def wait_for_pocketbase(client: PocketBaseClient, timeout_sec: float = 40.0) -> None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if client.health():
            return
        time.sleep(0.5)
    raise StorageError(f"PocketBase did not become ready at {client.base_url}")


def _field_names(collection: dict[str, Any]) -> set[str]:
    return {str(field.get("name")) for field in collection.get("fields") or []}


def _ensure_users_collection(client: PocketBaseClient) -> None:
    users = client.get_collection("users")
    if users is None:
        raise StorageError("PocketBase users collection is missing")
    existing = _field_names(users)
    fields = list(users.get("fields") or [])
    changed = False
    for field in USER_FIELDS:
        if field["name"] not in existing:
            fields.append(field)
            changed = True
    patch: dict[str, Any] = {}
    if changed:
        patch["fields"] = fields
    if users.get("createRule") is None:
        patch["createRule"] = ""
    if users.get("manageRule") is None:
        patch["manageRule"] = "id = @request.auth.id"
    if patch:
        client.update_collection(str(users["id"]), patch)


def _ensure_base_collection(client: PocketBaseClient, name: str, fields: list[dict[str, Any]]) -> None:
    existing = client.get_collection(name)
    if existing is None:
        client.create_collection(
            {
                "name": name,
                "type": "base",
                "fields": fields,
                "indexes": COLLECTION_INDEXES.get(name, []),
                "listRule": None,
                "viewRule": None,
                "createRule": None,
                "updateRule": None,
                "deleteRule": None,
            }
        )
        return
    present = _field_names(existing)
    missing = [field for field in fields if field["name"] not in present]
    if missing:
        client.update_collection(
            str(existing["id"]),
            {"fields": list(existing.get("fields") or []) + missing},
        )


def ensure_showcase_user(client: PocketBaseClient) -> str:
    found = None
    try:
        found = client.first_record("users", f'handle="{pb_quote(SHOWCASE_HANDLE)}"')
    except StorageError:
        found = None
    if found is None:
        found = client.first_record("users", 'email="showcase@thesisos.local"')
    if found is None:
        found = client.create_record(
            "users",
            {
                "email": "showcase@thesisos.local",
                "password": "showcase-hosted-demo",
                "passwordConfirm": "showcase-hosted-demo",
                "emailVisibility": False,
                "verified": True,
                "handle": SHOWCASE_HANDLE,
                "display_name": "Showcase Fund",
                "portfolio_public": True,
                "free_runs_used": 0,
                "free_runs_limit": 10,
                "settings": {},
                "portfolio": {"cash_pct": 100.0, "allocations": [], "updated_at": ""},
            },
        )
    else:
        client.update_record(
            "users",
            str(found["id"]),
            {
                "handle": SHOWCASE_HANDLE,
                "display_name": found.get("display_name") or "Showcase Fund",
                "portfolio_public": True,
                "free_runs_limit": int(found.get("free_runs_limit") or 10),
            },
        )
    return str(found["id"])


def bootstrap_pocketbase(client: PocketBaseClient | None = None) -> str:
    """Create hosted collections if needed and return the showcase user id."""
    if storage_backend() != "pocketbase":
        return ""
    owned = client is None
    pb = client or PocketBaseClient()
    try:
        wait_for_pocketbase(pb)
        pb.authenticate_admin()
        _ensure_users_collection(pb)
        for name, fields in BASE_COLLECTIONS.items():
            _ensure_base_collection(pb, name, fields)
        showcase_id = ensure_showcase_user(pb)
        from backend.storage import set_showcase_user_id

        set_showcase_user_id(showcase_id)
        from backend.showcase import seed_showcase_data

        seed_showcase_data()
        return showcase_id
    finally:
        if owned:
            pb.close()
