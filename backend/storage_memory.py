"""In-memory StorageBackend used by hosted-mode tests. Not a production backend."""

from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone

from backend.config import SHOWCASE_HANDLE, SHOWCASE_USER_ID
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
from backend.storage_file import (
    DEFAULT_WORKSPACE_SLUG,
    StorageError,
    canonicalize_routines,
    default_routines,
    default_workspace,
    unique_workspace_slug,
)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class MemoryStorage:
    def __init__(self) -> None:
        self.profiles: dict[str, Profile] = {}
        self.theses: dict[tuple[str, str], Thesis] = {}
        self.changelogs: dict[tuple[str, str], list[ChangelogEntry]] = {}
        self.sources: dict[tuple[str, str], dict[str, str]] = {}
        self.artifacts: dict[tuple[str, str], dict[str, str]] = {}
        self.inbox: dict[tuple[str, str], InboxClaim] = {}
        self.aggregations: dict[str, AggregationBook] = {}
        self.portfolios: dict[str, Portfolio] = {}
        self.settings: dict[str, AppSettings] = {}
        self.routines: dict[str, RoutinesFile] = {}
        self.workspaces: dict[tuple[str, str], Workspace] = {}
        self.workspace_messages: dict[tuple[str, str], list[ChatMessage]] = {}

    def ensure_layout(self) -> None:
        return None

    def ensure_profile(self, user_id: str, *, handle: str | None = None, display_name: str = "") -> Profile:
        existing = self.profiles.get(user_id)
        if existing is not None:
            return existing
        profile = Profile(
            user_id=user_id,
            handle=handle or f"user-{user_id[:8]}",
            display_name=display_name or handle or "CIO",
            portfolio_public=user_id == SHOWCASE_USER_ID,
            created_at=_now(),
        )
        if user_id == SHOWCASE_USER_ID:
            profile = profile.model_copy(update={"handle": SHOWCASE_HANDLE, "display_name": "Showcase Fund"})
        self.profiles[user_id] = profile
        self.portfolios.setdefault(
            user_id,
            Portfolio(cash_pct=100.0, allocations=[], updated_at=_now()),
        )
        self.routines.setdefault(user_id, RoutinesFile(routines=default_routines(), history=[]))
        self.ensure_default_workspace(user_id)
        return profile

    def load_profile(self, user_id: str) -> Profile:
        if user_id not in self.profiles:
            raise StorageError(f"Unknown profile {user_id}")
        return self.profiles[user_id]

    def load_profile_by_handle(self, handle: str) -> Profile:
        for profile in self.profiles.values():
            if profile.handle == handle:
                return profile
        raise StorageError(f"Unknown handle {handle}")

    def save_profile(self, profile: Profile) -> Profile:
        self.profiles[profile.user_id] = profile
        return profile

    def increment_free_runs(self, user_id: str) -> Profile:
        profile = self.ensure_profile(user_id)
        updated = profile.model_copy(update={"free_runs_used": profile.free_runs_used + 1})
        self.profiles[user_id] = updated
        return updated

    def list_thesis_slugs(self, user_id: str) -> list[str]:
        return sorted(slug for owner, slug in self.theses if owner == user_id)

    def thesis_exists(self, user_id: str, slug: str) -> bool:
        return (user_id, slug) in self.theses

    def slug_taken(self, slug: str) -> bool:
        return any(existing == slug for _owner, existing in self.theses)

    def thesis_workspace_ready(self, user_id: str, slug: str) -> bool:
        return self.thesis_exists(user_id, slug)

    def load_thesis(self, user_id: str, slug: str) -> Thesis:
        try:
            return self.theses[(user_id, slug)]
        except KeyError as exc:
            raise StorageError(f"Missing thesis {slug}") from exc

    def list_theses(self, user_id: str) -> list[Thesis]:
        return [self.load_thesis(user_id, slug) for slug in self.list_thesis_slugs(user_id)]

    def save_thesis(self, user_id: str, thesis: Thesis) -> None:
        self.ensure_profile(user_id)
        self.theses[(user_id, thesis.slug)] = thesis
        self.changelogs.setdefault((user_id, thesis.slug), [])
        self.sources.setdefault((user_id, thesis.slug), {})
        self.artifacts.setdefault((user_id, thesis.slug), {})

    def delete_thesis(self, user_id: str, slug: str) -> None:
        key = (user_id, slug)
        if key not in self.theses:
            raise StorageError(f"Missing thesis {slug}")
        self.theses.pop(key, None)
        self.changelogs.pop(key, None)
        self.sources.pop(key, None)
        self.artifacts.pop(key, None)

    def list_public_theses(self) -> list[tuple[str, Thesis]]:
        rows = [
            (owner, thesis)
            for (owner, _slug), thesis in self.theses.items()
            if thesis.visibility == "public"
        ]
        rows.sort(key=lambda item: item[1].updated_at, reverse=True)
        return rows

    def find_public_thesis(self, slug: str) -> tuple[str, Thesis] | None:
        showcase = self.theses.get((SHOWCASE_USER_ID, slug))
        if showcase is not None and showcase.visibility == "public":
            return SHOWCASE_USER_ID, showcase
        for (owner, thesis_slug), thesis in self.theses.items():
            if thesis_slug == slug and thesis.visibility == "public":
                return owner, thesis
        return None

    def load_changelog(self, user_id: str, slug: str) -> list[ChangelogEntry]:
        return list(self.changelogs.get((user_id, slug), []))

    def append_changelog(self, user_id: str, slug: str, entry: ChangelogEntry) -> None:
        self.changelogs.setdefault((user_id, slug), []).append(entry)

    def load_portfolio(self, user_id: str) -> Portfolio:
        if user_id not in self.portfolios:
            raise StorageError("Missing portfolio")
        return self.portfolios[user_id]

    def save_portfolio(self, user_id: str, portfolio: Portfolio) -> None:
        self.portfolios[user_id] = portfolio

    def list_inbox_claims(self, user_id: str) -> list[InboxClaim]:
        return [claim for (owner, _claim_id), claim in sorted(self.inbox.items()) if owner == user_id]

    def load_inbox_claim(self, user_id: str, claim_id: str) -> InboxClaim:
        try:
            return self.inbox[(user_id, claim_id)]
        except KeyError as exc:
            raise StorageError(f"Missing claim {claim_id}") from exc

    def save_inbox_claim(self, user_id: str, claim: InboxClaim) -> None:
        self.inbox[(user_id, claim.id)] = claim

    def load_aggregation_book(self, user_id: str) -> AggregationBook:
        return self.aggregations.get(user_id, AggregationBook())

    def save_aggregation_book(self, user_id: str, book: AggregationBook) -> None:
        self.aggregations[user_id] = book

    def save_source_text(self, user_id: str, slug: str, filename: str, content: str) -> None:
        self.sources.setdefault((user_id, slug), {})[filename] = content

    def load_source_text(self, user_id: str, slug: str, filename: str) -> str:
        try:
            return self.sources[(user_id, slug)][filename]
        except KeyError as exc:
            raise StorageError(f"Missing source {filename}") from exc

    def list_source_files(self, user_id: str, slug: str) -> list[str]:
        return sorted(self.sources.get((user_id, slug), {}))

    def copy_thesis_sources(self, source_user: str, source_slug: str, dest_user: str, dest_slug: str) -> None:
        for name in self.list_source_files(source_user, source_slug):
            self.save_source_text(dest_user, dest_slug, name, self.load_source_text(source_user, source_slug, name))

    def save_artifact_text(self, user_id: str, slug: str, filename: str, content: str) -> None:
        self.artifacts.setdefault((user_id, slug), {})[filename] = content

    def load_artifact_text(self, user_id: str, slug: str, filename: str) -> str:
        try:
            return self.artifacts[(user_id, slug)][filename]
        except KeyError as exc:
            raise StorageError(f"Missing artifact {filename}") from exc

    def list_artifact_files(self, user_id: str, slug: str) -> list[str]:
        return sorted(self.artifacts.get((user_id, slug), {}))

    def settings_file_exists(self, user_id: str) -> bool:
        return user_id in self.settings

    def load_settings(self, user_id: str) -> AppSettings:
        return self.settings.get(user_id, AppSettings())

    def save_settings(self, user_id: str, settings: AppSettings) -> None:
        self.settings[user_id] = settings

    def load_routines_file(self, user_id: str) -> RoutinesFile:
        payload = self.routines.get(user_id)
        if payload is None:
            payload = RoutinesFile(routines=default_routines(), history=[])
            self.routines[user_id] = payload
            return payload
        routines, changed = canonicalize_routines(payload.routines)
        if changed:
            payload = payload.model_copy(update={"routines": routines})
            self.routines[user_id] = payload
        return payload

    def save_routines_file(self, user_id: str, payload: RoutinesFile) -> None:
        self.routines[user_id] = payload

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

    def ensure_default_workspace(self, user_id: str) -> Workspace:
        existing = self.workspaces.get((user_id, DEFAULT_WORKSPACE_SLUG))
        if existing is not None:
            return existing
        workspace = default_workspace(_now())
        self.workspaces[(user_id, workspace.slug)] = workspace
        self.workspace_messages.setdefault((user_id, workspace.slug), [])
        return workspace

    def list_workspaces(self, user_id: str) -> list[Workspace]:
        self.ensure_profile(user_id)
        rows = [workspace for (owner, _slug), workspace in self.workspaces.items() if owner == user_id]
        rows.sort(key=lambda item: (not item.is_default, item.created_at, item.slug))
        return rows

    def load_workspace(self, user_id: str, slug: str) -> Workspace:
        self.ensure_profile(user_id)
        try:
            return self.workspaces[(user_id, slug)]
        except KeyError as exc:
            raise StorageError(f"Missing workspace {slug}") from exc

    def create_workspace(self, user_id: str, title: str) -> Workspace:
        cleaned = title.strip()
        if not cleaned:
            raise StorageError("Workspace title cannot be empty")
        self.ensure_profile(user_id)
        slug = unique_workspace_slug(cleaned, lambda candidate: (user_id, candidate) in self.workspaces)
        now = _now()
        workspace = Workspace(slug=slug, title=cleaned[:80], created_at=now, updated_at=now, is_default=False)
        self.workspaces[(user_id, slug)] = workspace
        self.workspace_messages[(user_id, slug)] = []
        return workspace

    def load_workspace_messages(self, user_id: str, slug: str) -> list[ChatMessage]:
        self.load_workspace(user_id, slug)
        return list(self.workspace_messages.get((user_id, slug), []))

    def save_workspace_messages(self, user_id: str, slug: str, messages: list[ChatMessage]) -> None:
        workspace = self.load_workspace(user_id, slug)
        self.workspace_messages[(user_id, slug)] = list(messages)
        self.workspaces[(user_id, slug)] = workspace.model_copy(update={"updated_at": _now()})

    def snapshot(self) -> dict[str, object]:
        return deepcopy(
            {
                "profiles": self.profiles,
                "theses": self.theses,
            }
        )


_MEMORY: MemoryStorage | None = None


def get_memory_storage() -> MemoryStorage:
    global _MEMORY
    if _MEMORY is None:
        _MEMORY = MemoryStorage()
    return _MEMORY


def reset_memory_storage() -> MemoryStorage:
    global _MEMORY
    _MEMORY = MemoryStorage()
    return _MEMORY
