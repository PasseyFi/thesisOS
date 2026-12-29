"""Storage adapter for ThesisOS.

``STORAGE_BACKEND=file`` keeps the local zero-DB workspace. Hosted mode uses
PocketBase. Desks and routes call this module only — never the filesystem.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Protocol

from backend.config import LOCAL_USER_ID, hosted_mode, storage_backend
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
from backend import storage_file
from backend.storage_file import StorageError, default_routines
from backend.storage_memory import get_memory_storage, reset_memory_storage

_current_user_id: ContextVar[str] = ContextVar("thesisos_user_id", default=LOCAL_USER_ID)
_pocketbase_backend = None
_showcase_user_id = ""


class StorageBackend(Protocol):
    """Minimal hosted/file contract. File mode keeps the original function API."""

    def load_thesis(self, slug: str) -> Thesis: ...
    def save_thesis(self, thesis: Thesis) -> None: ...


def current_user_id() -> str:
    return _current_user_id.get()


def set_current_user_id(user_id: str) -> object:
    return _current_user_id.set(user_id or LOCAL_USER_ID)


def reset_current_user_id(token: object) -> None:
    _current_user_id.reset(token)  # type: ignore[arg-type]


@contextmanager
def as_user(user_id: str) -> Iterator[None]:
    token = set_current_user_id(user_id)
    try:
        yield
    finally:
        reset_current_user_id(token)


def using_file_backend() -> bool:
    return storage_backend() == "file"


def _hosted_backend():
    name = storage_backend()
    if name == "memory":
        return get_memory_storage()
    if name == "pocketbase":
        global _pocketbase_backend
        if _pocketbase_backend is None:
            from backend.storage_pocketbase import PocketBaseStorage

            _pocketbase_backend = PocketBaseStorage()
        return _pocketbase_backend
    return None


def reset_storage_backend() -> None:
    global _pocketbase_backend, _showcase_user_id
    _pocketbase_backend = None
    _showcase_user_id = ""
    reset_memory_storage()


def set_showcase_user_id(user_id: str) -> None:
    global _showcase_user_id
    _showcase_user_id = user_id


def showcase_user_id() -> str:
    if storage_backend() == "file":
        return LOCAL_USER_ID
    if _showcase_user_id:
        return _showcase_user_id
    backend = _hosted_backend()
    if hasattr(backend, "showcase_user_id"):
        return backend.showcase_user_id()
    from backend.config import SHOWCASE_USER_ID

    return SHOWCASE_USER_ID


def _uid() -> str:
    if using_file_backend():
        return LOCAL_USER_ID
    user_id = current_user_id()
    if hosted_mode() and user_id == LOCAL_USER_ID:
        return showcase_user_id()
    return user_id


# Path helpers remain available for local file-mode tests.
theses_dir = storage_file.theses_dir
inbox_dir = storage_file.inbox_dir
aggregation_path = storage_file.aggregation_path
portfolio_path = storage_file.portfolio_path
settings_path = storage_file.settings_path
routines_path = storage_file.routines_path
workspaces_dir = storage_file.workspaces_dir
workspace_dir = storage_file.workspace_dir
workspace_json_path = storage_file.workspace_json_path
workspace_messages_path = storage_file.workspace_messages_path
thesis_dir = storage_file.thesis_dir
thesis_json_path = storage_file.thesis_json_path
changelog_path = storage_file.changelog_path
sources_dir = storage_file.sources_dir
artifacts_dir = storage_file.artifacts_dir


def ensure_layout() -> None:
    if using_file_backend():
        storage_file.ensure_layout()
        return
    backend = _hosted_backend()
    backend.ensure_layout()
    backend.ensure_profile(_uid())


def ensure_thesis_workspace(slug: str) -> Path:
    if using_file_backend():
        return storage_file.ensure_thesis_workspace(slug)
    return Path(slug)


def list_thesis_slugs() -> list[str]:
    if using_file_backend():
        return storage_file.list_thesis_slugs()
    return _hosted_backend().list_thesis_slugs(_uid())


def thesis_exists(slug: str) -> bool:
    if using_file_backend():
        return storage_file.thesis_exists(slug)
    return _hosted_backend().thesis_exists(_uid(), slug)


def slug_taken(slug: str) -> bool:
    """True when any workspace already uses this thesis slug."""
    if using_file_backend():
        return storage_file.thesis_exists(slug)
    return _hosted_backend().slug_taken(slug)


def thesis_workspace_ready(slug: str) -> bool:
    if using_file_backend():
        return storage_file.thesis_workspace_ready(slug)
    return _hosted_backend().thesis_workspace_ready(_uid(), slug)


def load_thesis(slug: str) -> Thesis:
    if using_file_backend():
        return storage_file.load_thesis(slug)
    return _hosted_backend().load_thesis(_uid(), slug)


def list_theses() -> list[Thesis]:
    if using_file_backend():
        return storage_file.list_theses()
    return _hosted_backend().list_theses(_uid())


def save_thesis(thesis: Thesis) -> None:
    if using_file_backend():
        storage_file.save_thesis(thesis)
        return
    _hosted_backend().save_thesis(_uid(), thesis)


def delete_thesis(slug: str) -> None:
    if using_file_backend():
        storage_file.delete_thesis(slug)
        return
    _hosted_backend().delete_thesis(_uid(), slug)


def find_public_thesis(slug: str) -> tuple[str, Thesis] | None:
    if using_file_backend():
        if not storage_file.thesis_exists(slug):
            return None
        thesis = storage_file.load_thesis(slug)
        if thesis.visibility != "public":
            return None
        return LOCAL_USER_ID, thesis
    return _hosted_backend().find_public_thesis(slug)


def list_public_theses() -> list[tuple[str, Thesis]]:
    if using_file_backend():
        rows = [
            (LOCAL_USER_ID, thesis)
            for thesis in storage_file.list_theses()
            if thesis.visibility == "public"
        ]
        rows.sort(key=lambda item: item[1].updated_at, reverse=True)
        return rows
    return _hosted_backend().list_public_theses()


def load_changelog(slug: str) -> list[ChangelogEntry]:
    if using_file_backend():
        return storage_file.load_changelog(slug)
    return _hosted_backend().load_changelog(_uid(), slug)


def load_changelog_for(user_id: str, slug: str) -> list[ChangelogEntry]:
    if using_file_backend():
        return storage_file.load_changelog(slug)
    return _hosted_backend().load_changelog(user_id, slug)


def append_changelog(slug: str, entry: ChangelogEntry) -> None:
    if using_file_backend():
        storage_file.append_changelog(slug, entry)
        return
    _hosted_backend().append_changelog(_uid(), slug, entry)


def load_portfolio() -> Portfolio:
    if using_file_backend():
        return storage_file.load_portfolio()
    return _hosted_backend().load_portfolio(_uid())


def save_portfolio(portfolio: Portfolio) -> None:
    if using_file_backend():
        storage_file.save_portfolio(portfolio)
        return
    _hosted_backend().save_portfolio(_uid(), portfolio)


def list_inbox_claims() -> list[InboxClaim]:
    if using_file_backend():
        return storage_file.list_inbox_claims()
    return _hosted_backend().list_inbox_claims(_uid())


def load_inbox_claim(claim_id: str) -> InboxClaim:
    if using_file_backend():
        return storage_file.load_inbox_claim(claim_id)
    return _hosted_backend().load_inbox_claim(_uid(), claim_id)


def save_inbox_claim(claim: InboxClaim) -> None:
    if using_file_backend():
        storage_file.save_inbox_claim(claim)
        return
    _hosted_backend().save_inbox_claim(_uid(), claim)


def load_aggregation_book() -> AggregationBook:
    if using_file_backend():
        return storage_file.load_aggregation_book()
    return _hosted_backend().load_aggregation_book(_uid())


def save_aggregation_book(book: AggregationBook) -> None:
    if using_file_backend():
        storage_file.save_aggregation_book(book)
        return
    _hosted_backend().save_aggregation_book(_uid(), book)


def save_source_text(slug: str, filename: str, content: str) -> Path:
    if using_file_backend():
        return storage_file.save_source_text(slug, filename, content)
    _hosted_backend().save_source_text(_uid(), slug, filename, content)
    return Path(filename)


def load_source_text(slug: str, filename: str) -> str:
    if using_file_backend():
        return storage_file.load_source_text(slug, filename)
    return _hosted_backend().load_source_text(_uid(), slug, filename)


def list_source_files(slug: str) -> list[str]:
    if using_file_backend():
        return storage_file.list_source_files(slug)
    return _hosted_backend().list_source_files(_uid(), slug)


def copy_thesis_sources(source_slug: str, dest_slug: str) -> None:
    copy_thesis_sources_from(_uid(), source_slug, dest_slug)


def copy_thesis_sources_from(source_user: str, source_slug: str, dest_slug: str) -> None:
    if using_file_backend():
        storage_file.copy_thesis_sources(source_slug, dest_slug)
        return
    _hosted_backend().copy_thesis_sources(source_user, source_slug, _uid(), dest_slug)


def save_artifact_text(slug: str, filename: str, content: str) -> Path:
    if using_file_backend():
        return storage_file.save_artifact_text(slug, filename, content)
    _hosted_backend().save_artifact_text(_uid(), slug, filename, content)
    return Path(filename)


def load_artifact_text(slug: str, filename: str) -> str:
    if using_file_backend():
        return storage_file.load_artifact_text(slug, filename)
    return _hosted_backend().load_artifact_text(_uid(), slug, filename)


def list_artifact_files(slug: str) -> list[str]:
    if using_file_backend():
        return storage_file.list_artifact_files(slug)
    return _hosted_backend().list_artifact_files(_uid(), slug)


def settings_file_exists() -> bool:
    if using_file_backend():
        return storage_file.settings_file_exists()
    return _hosted_backend().settings_file_exists(_uid())


def load_settings() -> AppSettings:
    if using_file_backend():
        return storage_file.load_settings()
    return _hosted_backend().load_settings(_uid())


def save_settings(settings: AppSettings) -> None:
    if using_file_backend():
        storage_file.save_settings(settings)
        return
    _hosted_backend().save_settings(_uid(), settings)


def load_routines_file() -> RoutinesFile:
    if using_file_backend():
        return storage_file.load_routines_file()
    return _hosted_backend().load_routines_file(_uid())


def save_routines_file(payload: RoutinesFile) -> None:
    if using_file_backend():
        storage_file.save_routines_file(payload)
        return
    _hosted_backend().save_routines_file(_uid(), payload)


def list_routines() -> list[Routine]:
    if using_file_backend():
        return storage_file.list_routines()
    return _hosted_backend().list_routines(_uid())


def load_routine(routine_id: str) -> Routine:
    if using_file_backend():
        return storage_file.load_routine(routine_id)
    return _hosted_backend().load_routine(_uid(), routine_id)


def save_routine(routine: Routine) -> Routine:
    if using_file_backend():
        return storage_file.save_routine(routine)
    return _hosted_backend().save_routine(_uid(), routine)


def list_routine_history(limit: int = 100) -> list[RoutineRun]:
    if using_file_backend():
        return storage_file.list_routine_history(limit)
    return _hosted_backend().list_routine_history(_uid(), limit)


def append_routine_run(run: RoutineRun, history_limit: int = 200) -> RoutineRun:
    if using_file_backend():
        return storage_file.append_routine_run(run, history_limit)
    return _hosted_backend().append_routine_run(_uid(), run, history_limit)


def ensure_profile(user_id: str, *, handle: str | None = None, display_name: str = "") -> Profile:
    if using_file_backend():
        return Profile(
            user_id=LOCAL_USER_ID,
            handle="local",
            display_name="Local CIO",
            portfolio_public=True,
            created_at="",
        )
    return _hosted_backend().ensure_profile(user_id, handle=handle, display_name=display_name)


def load_profile(user_id: str) -> Profile:
    if using_file_backend():
        return ensure_profile(user_id)
    return _hosted_backend().load_profile(user_id)


def load_profile_by_handle(handle: str) -> Profile:
    if using_file_backend():
        if handle in {"local", "showcase"}:
            return ensure_profile(LOCAL_USER_ID)
        raise StorageError(f"Unknown handle {handle}")
    return _hosted_backend().load_profile_by_handle(handle)


def save_profile(profile: Profile) -> Profile:
    if using_file_backend():
        return profile
    return _hosted_backend().save_profile(profile)


def increment_free_runs(user_id: str) -> Profile:
    if using_file_backend():
        return ensure_profile(user_id)
    return _hosted_backend().increment_free_runs(user_id)


def load_portfolio_for(user_id: str) -> Portfolio:
    if using_file_backend():
        return storage_file.load_portfolio()
    return _hosted_backend().load_portfolio(user_id)


def list_theses_for(user_id: str) -> list[Thesis]:
    if using_file_backend():
        return storage_file.list_theses()
    return _hosted_backend().list_theses(user_id)


def ensure_default_workspace() -> Workspace:
    if using_file_backend():
        storage_file.ensure_layout()
        return storage_file.ensure_default_workspace()
    return _hosted_backend().ensure_default_workspace(_uid())


def list_workspaces() -> list[Workspace]:
    if using_file_backend():
        return storage_file.list_workspaces()
    return _hosted_backend().list_workspaces(_uid())


def load_workspace(slug: str) -> Workspace:
    if using_file_backend():
        storage_file.ensure_layout()
        return storage_file.load_workspace(slug)
    return _hosted_backend().load_workspace(_uid(), slug)


def create_workspace(title: str) -> Workspace:
    if using_file_backend():
        return storage_file.create_workspace(title)
    return _hosted_backend().create_workspace(_uid(), title)


def load_workspace_messages(slug: str) -> list[ChatMessage]:
    if using_file_backend():
        storage_file.ensure_layout()
        return storage_file.load_workspace_messages(slug)
    return _hosted_backend().load_workspace_messages(_uid(), slug)


def save_workspace_messages(slug: str, messages: list[ChatMessage]) -> None:
    if using_file_backend():
        storage_file.save_workspace_messages(slug, messages)
        return
    _hosted_backend().save_workspace_messages(_uid(), slug, messages)
