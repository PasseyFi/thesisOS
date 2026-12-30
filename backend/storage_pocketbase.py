"""PocketBaseStorage: hosted adapter over the internal PocketBase HTTP API."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from backend.config import SHOWCASE_HANDLE
from backend.models import (
    AggregationBook,
    AppSettings,
    ChangelogEntry,
    ChatMessage,
    InboxClaim,
    Portfolio,
    Profile,
    Routine,
    RoutineRun,
    RoutinesFile,
    Thesis,
    Workspace,
)
from backend.pb_client import PocketBaseClient, pb_quote
from backend.storage_file import (
    DEFAULT_WORKSPACE_SLUG,
    StorageError,
    canonicalize_routines,
    default_routines,
    default_workspace,
    unique_workspace_slug,
)

_WORKSPACE_ROUTINE_ID = "_workspace"


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class PocketBaseStorage:
    def __init__(self, client: PocketBaseClient | None = None) -> None:
        self._client = client or PocketBaseClient()
        self._showcase_id = ""

    def ensure_layout(self) -> None:
        return None

    def showcase_user_id(self) -> str:
        if self._showcase_id:
            return self._showcase_id
        record = None
        try:
            record = self._client.first_record("users", f'handle="{pb_quote(SHOWCASE_HANDLE)}"')
        except StorageError:
            record = None
        if record is None:
            record = self._client.first_record("users", 'email="showcase@thesisos.local"')
        if record is None:
            raise StorageError("Showcase user is missing")
        self._showcase_id = str(record["id"])
        return self._showcase_id

    def _profile_from_record(self, record: dict[str, Any]) -> Profile:
        settings = record.get("settings") or {}
        if not isinstance(settings, dict):
            settings = {}
        handle = str(record.get("handle") or f"user-{str(record.get('id') or '')[:8]}")
        return Profile(
            user_id=str(record["id"]),
            handle=handle,
            display_name=str(record.get("display_name") or handle),
            portfolio_public=bool(record.get("portfolio_public")),
            free_runs_used=int(record.get("free_runs_used") or 0),
            free_runs_limit=int(record.get("free_runs_limit") or 10),
            settings=settings,
            created_at=str(record.get("created") or ""),
        )

    def ensure_profile(self, user_id: str, *, handle: str | None = None, display_name: str = "") -> Profile:
        try:
            record = self._client.get_record("users", user_id)
        except StorageError as exc:
            raise StorageError(f"Unknown profile {user_id}") from exc
        updates: dict[str, Any] = {}
        if not str(record.get("handle") or "").strip():
            updates["handle"] = handle or f"user-{user_id[:8]}"
        if not str(record.get("display_name") or "").strip():
            updates["display_name"] = display_name or updates.get("handle") or "CIO"
        if record.get("free_runs_limit") in {None, 0}:
            updates["free_runs_limit"] = 10
        portfolio = record.get("portfolio")
        if not isinstance(portfolio, dict) or "cash_pct" not in portfolio:
            updates["portfolio"] = Portfolio(cash_pct=100.0, allocations=[], updated_at=_now()).model_dump()
        if updates:
            record = self._client.update_record("users", user_id, updates)
        self.ensure_default_workspace(user_id)
        return self._profile_from_record(record)

    def load_profile(self, user_id: str) -> Profile:
        return self.ensure_profile(user_id)

    def load_profile_by_handle(self, handle: str) -> Profile:
        record = self._client.first_record("users", f'handle="{pb_quote(handle)}"')
        if record is None:
            raise StorageError(f"Unknown handle {handle}")
        return self._profile_from_record(record)

    def save_profile(self, profile: Profile) -> Profile:
        record = self._client.update_record(
            "users",
            profile.user_id,
            {
                "handle": profile.handle,
                "display_name": profile.display_name,
                "portfolio_public": profile.portfolio_public,
                "free_runs_used": profile.free_runs_used,
                "free_runs_limit": profile.free_runs_limit,
                "settings": profile.settings,
            },
        )
        return self._profile_from_record(record)

    def increment_free_runs(self, user_id: str) -> Profile:
        profile = self.ensure_profile(user_id)
        return self.save_profile(profile.model_copy(update={"free_runs_used": profile.free_runs_used + 1}))

    def _thesis_record(self, user_id: str, slug: str) -> dict[str, Any] | None:
        return self._client.first_record(
            "theses",
            f'user_id="{pb_quote(user_id)}" && slug="{pb_quote(slug)}"',
        )

    def list_thesis_slugs(self, user_id: str) -> list[str]:
        records = self._client.list_records("theses", filter_expr=f'user_id="{pb_quote(user_id)}"')
        return sorted(str(record["slug"]) for record in records)

    def thesis_exists(self, user_id: str, slug: str) -> bool:
        return self._thesis_record(user_id, slug) is not None

    def slug_taken(self, slug: str) -> bool:
        return self._client.first_record("theses", f'slug="{pb_quote(slug)}"') is not None

    def thesis_workspace_ready(self, user_id: str, slug: str) -> bool:
        return self.thesis_exists(user_id, slug)

    def load_thesis(self, user_id: str, slug: str) -> Thesis:
        record = self._thesis_record(user_id, slug)
        if record is None:
            raise StorageError(f"Missing thesis {slug}")
        return Thesis.model_validate(record.get("data") or {})

    def list_theses(self, user_id: str) -> list[Thesis]:
        records = self._client.list_records("theses", filter_expr=f'user_id="{pb_quote(user_id)}"')
        theses = [Thesis.model_validate(record.get("data") or {}) for record in records]
        theses.sort(key=lambda item: item.slug)
        return theses

    def save_thesis(self, user_id: str, thesis: Thesis) -> None:
        self.ensure_profile(user_id)
        existing = self._thesis_record(user_id, thesis.slug)
        payload = {
            "user_id": user_id,
            "slug": thesis.slug,
            "visibility": thesis.visibility,
            "forked_from": thesis.forked_from or "",
            "data": thesis.model_dump(),
            "sources": (existing or {}).get("sources") or {},
            "artifacts": (existing or {}).get("artifacts") or {},
        }
        if existing is None:
            self._client.create_record("theses", payload)
        else:
            self._client.update_record("theses", str(existing["id"]), payload)

    def delete_thesis(self, user_id: str, slug: str) -> None:
        record = self._thesis_record(user_id, slug)
        if record is None:
            raise StorageError(f"Missing thesis {slug}")
        changelog_rows = self._client.list_records(
            "changelog",
            filter_expr=f'user_id="{pb_quote(user_id)}" && thesis_slug="{pb_quote(slug)}"',
        )
        for row in changelog_rows:
            self._client.delete_record("changelog", str(row["id"]))
        self._client.delete_record("theses", str(record["id"]))

    def list_public_theses(self) -> list[tuple[str, Thesis]]:
        records = self._client.list_records("theses", filter_expr='visibility="public"')
        rows = [
            (str(record.get("user_id") or ""), Thesis.model_validate(record.get("data") or {}))
            for record in records
        ]
        rows.sort(key=lambda item: item[1].updated_at, reverse=True)
        return rows

    def find_public_thesis(self, slug: str) -> tuple[str, Thesis] | None:
        showcase_id = self.showcase_user_id()
        showcase = self._thesis_record(showcase_id, slug)
        if showcase is not None:
            thesis = Thesis.model_validate(showcase.get("data") or {})
            if thesis.visibility == "public":
                return showcase_id, thesis
        record = self._client.first_record(
            "theses",
            f'slug="{pb_quote(slug)}" && visibility="public"',
        )
        if record is None:
            return None
        return str(record["user_id"]), Thesis.model_validate(record.get("data") or {})

    def load_changelog(self, user_id: str, slug: str) -> list[ChangelogEntry]:
        records = self._client.list_records(
            "changelog",
            filter_expr=f'user_id="{pb_quote(user_id)}" && thesis_slug="{pb_quote(slug)}"',
        )
        entries = [
            ChangelogEntry(
                ts=str(record.get("ts") or ""),
                actor=record.get("actor"),
                action=str(record.get("action") or ""),
                summary=str(record.get("summary") or ""),
            )
            for record in records
        ]
        entries.sort(key=lambda item: item.ts)
        return entries

    def append_changelog(self, user_id: str, slug: str, entry: ChangelogEntry) -> None:
        self._client.create_record(
            "changelog",
            {
                "user_id": user_id,
                "thesis_slug": slug,
                "ts": entry.ts,
                "actor": entry.actor,
                "action": entry.action,
                "summary": entry.summary,
            },
        )

    def load_portfolio(self, user_id: str) -> Portfolio:
        record = self._client.get_record("users", user_id)
        raw = record.get("portfolio") or {}
        if not raw or "cash_pct" not in raw:
            return Portfolio(cash_pct=100.0, allocations=[], updated_at=_now())
        return Portfolio.model_validate(raw)

    def save_portfolio(self, user_id: str, portfolio: Portfolio) -> None:
        self.ensure_profile(user_id)
        self._client.update_record("users", user_id, {"portfolio": portfolio.model_dump()})

    def list_inbox_claims(self, user_id: str) -> list[InboxClaim]:
        records = self._client.list_records("inbox_claims", filter_expr=f'user_id="{pb_quote(user_id)}"')
        claims = [InboxClaim.model_validate(record.get("data") or {}) for record in records]
        claims.sort(key=lambda item: item.id)
        return claims

    def load_inbox_claim(self, user_id: str, claim_id: str) -> InboxClaim:
        record = self._client.first_record(
            "inbox_claims",
            f'user_id="{pb_quote(user_id)}" && claim_id="{pb_quote(claim_id)}"',
        )
        if record is None:
            raise StorageError(f"Missing claim {claim_id}")
        return InboxClaim.model_validate(record.get("data") or {})

    def save_inbox_claim(self, user_id: str, claim: InboxClaim) -> None:
        self.ensure_profile(user_id)
        existing = self._client.first_record(
            "inbox_claims",
            f'user_id="{pb_quote(user_id)}" && claim_id="{pb_quote(claim.id)}"',
        )
        payload = {"user_id": user_id, "claim_id": claim.id, "data": claim.model_dump()}
        if existing is None:
            self._client.create_record("inbox_claims", payload)
        else:
            self._client.update_record("inbox_claims", str(existing["id"]), payload)

    def load_aggregation_book(self, user_id: str) -> AggregationBook:
        record = self._client.first_record("aggregations", f'user_id="{pb_quote(user_id)}"')
        if record is None:
            return AggregationBook()
        return AggregationBook.model_validate(record.get("data") or {})

    def save_aggregation_book(self, user_id: str, book: AggregationBook) -> None:
        self.ensure_profile(user_id)
        existing = self._client.first_record("aggregations", f'user_id="{pb_quote(user_id)}"')
        payload = {"user_id": user_id, "data": book.model_dump()}
        if existing is None:
            self._client.create_record("aggregations", payload)
        else:
            self._client.update_record("aggregations", str(existing["id"]), payload)

    def _maps(self, user_id: str, slug: str) -> tuple[dict[str, Any], dict[str, str], dict[str, str]]:
        record = self._thesis_record(user_id, slug)
        if record is None:
            raise StorageError(f"Missing thesis {slug}")
        sources = dict(record.get("sources") or {})
        artifacts = dict(record.get("artifacts") or {})
        return record, sources, artifacts

    def save_source_text(self, user_id: str, slug: str, filename: str, content: str) -> None:
        record, sources, artifacts = self._maps(user_id, slug)
        sources[filename] = content
        self._client.update_record("theses", str(record["id"]), {"sources": sources, "artifacts": artifacts})

    def load_source_text(self, user_id: str, slug: str, filename: str) -> str:
        _record, sources, _artifacts = self._maps(user_id, slug)
        if filename not in sources:
            raise StorageError(f"Missing source {filename}")
        return str(sources[filename])

    def list_source_files(self, user_id: str, slug: str) -> list[str]:
        try:
            _record, sources, _artifacts = self._maps(user_id, slug)
        except StorageError:
            return []
        return sorted(sources)

    def copy_thesis_sources(self, source_user: str, source_slug: str, dest_user: str, dest_slug: str) -> None:
        for name in self.list_source_files(source_user, source_slug):
            self.save_source_text(dest_user, dest_slug, name, self.load_source_text(source_user, source_slug, name))

    def save_artifact_text(self, user_id: str, slug: str, filename: str, content: str) -> None:
        record, sources, artifacts = self._maps(user_id, slug)
        artifacts[filename] = content
        self._client.update_record("theses", str(record["id"]), {"sources": sources, "artifacts": artifacts})

    def load_artifact_text(self, user_id: str, slug: str, filename: str) -> str:
        _record, _sources, artifacts = self._maps(user_id, slug)
        if filename not in artifacts:
            raise StorageError(f"Missing artifact {filename}")
        return str(artifacts[filename])

    def list_artifact_files(self, user_id: str, slug: str) -> list[str]:
        try:
            _record, _sources, artifacts = self._maps(user_id, slug)
        except StorageError:
            return []
        return sorted(artifacts)

    def settings_file_exists(self, user_id: str) -> bool:
        profile = self.ensure_profile(user_id)
        return bool(profile.settings)

    def load_settings(self, user_id: str) -> AppSettings:
        profile = self.ensure_profile(user_id)
        if not profile.settings:
            return AppSettings()
        return AppSettings.model_validate(profile.settings)

    def save_settings(self, user_id: str, settings: AppSettings) -> None:
        profile = self.ensure_profile(user_id)
        self.save_profile(profile.model_copy(update={"settings": settings.model_dump()}))

    def _routines_record(self, user_id: str) -> dict[str, Any] | None:
        return self._client.first_record(
            "routines",
            f'user_id="{pb_quote(user_id)}" && routine_id="{_WORKSPACE_ROUTINE_ID}"',
        )

    def load_routines_file(self, user_id: str) -> RoutinesFile:
        record = self._routines_record(user_id)
        if record is None:
            payload = RoutinesFile(routines=default_routines(), history=[])
            self.save_routines_file(user_id, payload)
            return payload
        loaded = RoutinesFile.model_validate(record.get("data") or {})
        if not loaded.routines:
            loaded = loaded.model_copy(update={"routines": default_routines()})
            self.save_routines_file(user_id, loaded)
            return loaded
        routines, changed = canonicalize_routines(loaded.routines)
        if changed:
            loaded = loaded.model_copy(update={"routines": routines})
            self.save_routines_file(user_id, loaded)
        return loaded

    def save_routines_file(self, user_id: str, payload: RoutinesFile) -> None:
        self.ensure_profile(user_id)
        existing = self._routines_record(user_id)
        body = {"user_id": user_id, "routine_id": _WORKSPACE_ROUTINE_ID, "data": payload.model_dump()}
        if existing is None:
            self._client.create_record("routines", body)
        else:
            self._client.update_record("routines", str(existing["id"]), body)
        for routine in payload.routines:
            current = self._client.first_record(
                "routines",
                f'user_id="{pb_quote(user_id)}" && routine_id="{pb_quote(routine.id)}"',
            )
            item = {"user_id": user_id, "routine_id": routine.id, "data": routine.model_dump()}
            if current is None:
                self._client.create_record("routines", item)
            else:
                self._client.update_record("routines", str(current["id"]), item)

    def list_routines(self, user_id: str) -> list[Routine]:
        return self.load_routines_file(user_id).routines

    def load_routine(self, user_id: str, routine_id: str) -> Routine:
        for routine in self.list_routines(user_id):
            if routine.id == routine_id:
                return routine
        raise StorageError(f"Unknown routine {routine_id}")

    def save_routine(self, user_id: str, routine: Routine) -> Routine:
        payload = self.load_routines_file(user_id)
        routines = [routine if item.id == routine.id else item for item in payload.routines]
        if all(item.id != routine.id for item in payload.routines):
            routines.append(routine)
        self.save_routines_file(user_id, payload.model_copy(update={"routines": routines}))
        return routine

    def list_routine_history(self, user_id: str, limit: int = 100) -> list[RoutineRun]:
        history = self.load_routines_file(user_id).history
        return list(reversed(history[-limit:]))

    def _workspace_record(self, user_id: str, slug: str) -> dict[str, Any] | None:
        return self._client.first_record(
            "workspaces",
            f'user_id="{pb_quote(user_id)}" && slug="{pb_quote(slug)}"',
        )

    def ensure_default_workspace(self, user_id: str) -> Workspace:
        existing = self._workspace_record(user_id, DEFAULT_WORKSPACE_SLUG)
        if existing is not None:
            return Workspace.model_validate(existing.get("data") or {})
        workspace = default_workspace(_now())
        self._client.create_record(
            "workspaces",
            {
                "user_id": user_id,
                "slug": workspace.slug,
                "data": workspace.model_dump(),
                "messages": [],
            },
        )
        return workspace

    def list_workspaces(self, user_id: str) -> list[Workspace]:
        self.ensure_profile(user_id)
        self.ensure_default_workspace(user_id)
        records = self._client.list_records("workspaces", filter_expr=f'user_id="{pb_quote(user_id)}"')
        rows = [Workspace.model_validate(record.get("data") or {}) for record in records]
        rows.sort(key=lambda item: (not item.is_default, item.created_at, item.slug))
        return rows

    def load_workspace(self, user_id: str, slug: str) -> Workspace:
        self.ensure_profile(user_id)
        record = self._workspace_record(user_id, slug)
        if record is None:
            raise StorageError(f"Missing workspace {slug}")
        return Workspace.model_validate(record.get("data") or {})

    def create_workspace(self, user_id: str, title: str) -> Workspace:
        cleaned = title.strip()
        if not cleaned:
            raise StorageError("Workspace title cannot be empty")
        self.ensure_profile(user_id)
        self.ensure_default_workspace(user_id)
        existing = {
            str(record.get("slug") or "")
            for record in self._client.list_records("workspaces", filter_expr=f'user_id="{pb_quote(user_id)}"')
        }
        slug = unique_workspace_slug(cleaned, existing.__contains__)
        now = _now()
        workspace = Workspace(slug=slug, title=cleaned[:80], created_at=now, updated_at=now, is_default=False)
        self._client.create_record(
            "workspaces",
            {
                "user_id": user_id,
                "slug": workspace.slug,
                "data": workspace.model_dump(),
                "messages": [],
            },
        )
        return workspace

    def load_workspace_messages(self, user_id: str, slug: str) -> list[ChatMessage]:
        record = self._workspace_record(user_id, slug)
        if record is None:
            raise StorageError(f"Missing workspace {slug}")
        raw = record.get("messages") or []
        return [ChatMessage.model_validate(item) for item in raw]

    def save_workspace_messages(self, user_id: str, slug: str, messages: list[ChatMessage]) -> None:
        record = self._workspace_record(user_id, slug)
        if record is None:
            raise StorageError(f"Missing workspace {slug}")
        workspace = Workspace.model_validate(record.get("data") or {}).model_copy(update={"updated_at": _now()})
        self._client.update_record(
            "workspaces",
            str(record["id"]),
            {"data": workspace.model_dump(), "messages": [item.model_dump() for item in messages]},
        )

    def append_routine_run(self, user_id: str, run: RoutineRun, history_limit: int = 200) -> RoutineRun:
        payload = self.load_routines_file(user_id)
        history = [*payload.history, run][-history_limit:]
        routines = []
        for routine in payload.routines:
            if routine.id == run.routine_id:
                routines.append(
                    routine.model_copy(update={"last_run_at": run.finished_at, "last_status": run.status})
                )
            else:
                routines.append(routine)
        self.save_routines_file(user_id, RoutinesFile(routines=routines, history=history))
        return run
