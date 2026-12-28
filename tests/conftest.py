"""Shared fixtures. Mutation tests run against a copied workspace, never the seed book."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SEED_DATA = ROOT / "data"


@pytest.fixture(autouse=True)
def _disable_scheduler(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("THESISOS_DISABLE_SCHEDULER", "true")
    monkeypatch.setenv("HOSTED_MODE", "false")
    monkeypatch.setenv("STORAGE_BACKEND", "file")
    from backend.storage import reset_storage_backend

    reset_storage_backend()


@pytest.fixture
def isolated_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    dest = tmp_path / "data"
    shutil.copytree(
        SEED_DATA,
        dest,
        ignore=shutil.ignore_patterns("settings.json", "routines.json", "aggregation.json"),
    )
    monkeypatch.setenv("THESISOS_DATA_DIR", str(dest))
    monkeypatch.setenv("DEMO_MODE", "true")
    monkeypatch.setenv("THESISOS_DISABLE_SCHEDULER", "true")
    for key in (
        "OPENROUTER_API_KEY",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "GROQ_API_KEY",
        "LITELLM_API_KEY",
    ):
        monkeypatch.delenv(key, raising=False)
    return dest
