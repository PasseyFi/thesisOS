"""FileWorkspaceStorage: zero-DB ``data/`` workspaces for local OSS mode.

Desks and API routes must never call ``open()`` or touch the filesystem
directly. Thesis research lives under ``data/theses/<slug>/``. Personal
portfolio sizing lives in ``data/portfolio.json`` and is never mixed into
``thesis.json``.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from backend.config import data_dir
from backend.models import (
    AppSettings,
    ChangelogEntry,
    InboxClaim,
    Portfolio,
    Routine,
    RoutineRun,
    RoutinesFile,
    Thesis,
)

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SAFE_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


class StorageError(Exception):
    """Raised when a workspace path is invalid or a required file is missing."""


def _root() -> Path:
    return data_dir()


def theses_dir() -> Path:
    return _root() / "theses"


def inbox_dir() -> Path:
    return _root() / "inbox"


def portfolio_path() -> Path:
    return _root() / "portfolio.json"


def settings_path() -> Path:
    return _root() / "settings.json"


def routines_path() -> Path:
    return _root() / "routines.json"


def thesis_dir(slug: str) -> Path:
    _validate_slug(slug)
    return theses_dir() / slug


def thesis_json_path(slug: str) -> Path:
    return thesis_dir(slug) / "thesis.json"


def changelog_path(slug: str) -> Path:
    return thesis_dir(slug) / "changelog.jsonl"


def sources_dir(slug: str) -> Path:
    return thesis_dir(slug) / "sources"


def artifacts_dir(slug: str) -> Path:
    return thesis_dir(slug) / "artifacts"


def _validate_slug(slug: str) -> None:
    if not _SLUG_RE.fullmatch(slug):
        raise StorageError(f"Invalid thesis slug: {slug!r}")


def _validate_filename(name: str) -> None:
    if not _SAFE_NAME_RE.fullmatch(name) or name in {".", ".."}:
        raise StorageError(f"Invalid file name: {name!r}")


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(path.name + ".tmp")
    tmp_path.write_text(content, encoding="utf-8")
    os.replace(tmp_path, path)


def _read_text(path: Path) -> str:
    if not path.is_file():
        raise StorageError(f"Missing file: {path}")
    return path.read_text(encoding="utf-8")


def ensure_layout() -> None:
    """Create the top-level workspace directories if they do not exist."""
    theses_dir().mkdir(parents=True, exist_ok=True)
    inbox_dir().mkdir(parents=True, exist_ok=True)


def ensure_thesis_workspace(slug: str) -> Path:
    workspace = thesis_dir(slug)
    workspace.mkdir(parents=True, exist_ok=True)
    sources_dir(slug).mkdir(parents=True, exist_ok=True)
    artifacts_dir(slug).mkdir(parents=True, exist_ok=True)
    return workspace


def list_thesis_slugs() -> list[str]:
    ensure_layout()
    slugs: list[str] = []
    for child in sorted(theses_dir().iterdir()):
        if child.is_dir() and (child / "thesis.json").is_file():
            slugs.append(child.name)
    return slugs


def thesis_exists(slug: str) -> bool:
    try:
        return thesis_json_path(slug).is_file()
    except StorageError:
        return False


def thesis_workspace_ready(slug: str) -> bool:
    try:
        return (
            thesis_json_path(slug).is_file()
            and changelog_path(slug).is_file()
            and sources_dir(slug).is_dir()
            and artifacts_dir(slug).is_dir()
        )
    except StorageError:
        return False


def load_thesis(slug: str) -> Thesis:
    raw = json.loads(_read_text(thesis_json_path(slug)))
    return Thesis.model_validate(raw)


def list_theses() -> list[Thesis]:
    return [load_thesis(slug) for slug in list_thesis_slugs()]


def save_thesis(thesis: Thesis) -> None:
    ensure_thesis_workspace(thesis.slug)
    payload = json.dumps(thesis.model_dump(), indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(thesis_json_path(thesis.slug), payload)


def load_changelog(slug: str) -> list[ChangelogEntry]:
    path = changelog_path(slug)
    if not path.is_file():
        return []
    entries: list[ChangelogEntry] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        entries.append(ChangelogEntry.model_validate(json.loads(stripped)))
    return entries


def append_changelog(slug: str, entry: ChangelogEntry) -> None:
    """Append-only audit trail. Rewritten atomically so a crash cannot truncate a line."""
    ensure_thesis_workspace(slug)
    existing = load_changelog(slug)
    existing.append(entry)
    lines = [json.dumps(item.model_dump(), ensure_ascii=False) for item in existing]
    _atomic_write_text(changelog_path(slug), "\n".join(lines) + "\n")


def load_portfolio() -> Portfolio:
    raw = json.loads(_read_text(portfolio_path()))
    return Portfolio.model_validate(raw)


def save_portfolio(portfolio: Portfolio) -> None:
    payload = json.dumps(portfolio.model_dump(), indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(portfolio_path(), payload)


def list_inbox_claims() -> list[InboxClaim]:
    ensure_layout()
    claims: list[InboxClaim] = []
    for path in sorted(inbox_dir().glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        claims.append(InboxClaim.model_validate(raw))
    return claims


def load_inbox_claim(claim_id: str) -> InboxClaim:
    _validate_filename(claim_id)
    path = inbox_dir() / f"{claim_id}.json"
    raw = json.loads(_read_text(path))
    return InboxClaim.model_validate(raw)


def save_inbox_claim(claim: InboxClaim) -> None:
    _validate_filename(claim.id)
    ensure_layout()
    payload = json.dumps(claim.model_dump(), indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(inbox_dir() / f"{claim.id}.json", payload)


def save_source_text(slug: str, filename: str, content: str) -> Path:
    _validate_filename(filename)
    ensure_thesis_workspace(slug)
    path = sources_dir(slug) / filename
    _atomic_write_text(path, content)
    return path


def load_source_text(slug: str, filename: str) -> str:
    _validate_filename(filename)
    return _read_text(sources_dir(slug) / filename)


def list_source_files(slug: str) -> list[str]:
    directory = sources_dir(slug)
    if not directory.is_dir():
        return []
    return sorted(path.name for path in directory.iterdir() if path.is_file())


def copy_thesis_sources(source_slug: str, dest_slug: str) -> None:
    """Clone source files into a forked workspace. Disk I/O stays in this module."""
    ensure_thesis_workspace(dest_slug)
    for name in list_source_files(source_slug):
        save_source_text(dest_slug, name, load_source_text(source_slug, name))


def save_artifact_text(slug: str, filename: str, content: str) -> Path:
    _validate_filename(filename)
    ensure_thesis_workspace(slug)
    path = artifacts_dir(slug) / filename
    _atomic_write_text(path, content)
    return path


def load_artifact_text(slug: str, filename: str) -> str:
    _validate_filename(filename)
    return _read_text(artifacts_dir(slug) / filename)


def list_artifact_files(slug: str) -> list[str]:
    directory = artifacts_dir(slug)
    if not directory.is_dir():
        return []
    return sorted(path.name for path in directory.iterdir() if path.is_file())


def default_routines() -> list[Routine]:
    return [
        Routine(
            id="price-watchtower",
            name="Price Watchtower",
            kind="price_watchtower",
            enabled=True,
            interval="1h",
        ),
        Routine(
            id="full-thesis-interrogation",
            name="Full Thesis Interrogation",
            kind="full_watchtower",
            enabled=False,
            interval="daily",
        ),
    ]


def settings_file_exists() -> bool:
    return settings_path().is_file()


def load_settings() -> AppSettings:
    path = settings_path()
    if not path.is_file():
        return AppSettings()
    raw = json.loads(_read_text(path))
    return AppSettings.model_validate(raw)


def save_settings(settings: AppSettings) -> None:
    ensure_layout()
    payload = json.dumps(settings.model_dump(), indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(settings_path(), payload)


def load_routines_file() -> RoutinesFile:
    ensure_layout()
    path = routines_path()
    if not path.is_file():
        seeded = RoutinesFile(routines=default_routines(), history=[])
        save_routines_file(seeded)
        return seeded
    raw = json.loads(_read_text(path))
    loaded = RoutinesFile.model_validate(raw)
    if not loaded.routines:
        loaded = loaded.model_copy(update={"routines": default_routines()})
        save_routines_file(loaded)
    return loaded


def save_routines_file(payload: RoutinesFile) -> None:
    ensure_layout()
    text = json.dumps(payload.model_dump(), indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(routines_path(), text)


def list_routines() -> list[Routine]:
    return load_routines_file().routines


def load_routine(routine_id: str) -> Routine:
    _validate_filename(routine_id)
    for routine in list_routines():
        if routine.id == routine_id:
            return routine
    raise StorageError(f"Unknown routine {routine_id}")


def save_routine(routine: Routine) -> Routine:
    payload = load_routines_file()
    routines = [routine if item.id == routine.id else item for item in payload.routines]
    if all(item.id != routine.id for item in payload.routines):
        routines.append(routine)
    save_routines_file(payload.model_copy(update={"routines": routines}))
    return routine


def list_routine_history(limit: int = 100) -> list[RoutineRun]:
    history = load_routines_file().history
    return list(reversed(history[-limit:]))


def append_routine_run(run: RoutineRun, history_limit: int = 200) -> RoutineRun:
    payload = load_routines_file()
    history = [*payload.history, run][-history_limit:]
    routines = []
    for routine in payload.routines:
        if routine.id == run.routine_id:
            routines.append(
                routine.model_copy(update={"last_run_at": run.finished_at, "last_status": run.status})
            )
        else:
            routines.append(routine)
    save_routines_file(RoutinesFile(routines=routines, history=history))
    return run
