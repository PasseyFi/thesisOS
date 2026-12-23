"""Scoped thesis chat and insight capture."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from backend.llm import LLMError, consume_hosted_run
from backend.models import (
    ChangelogEntry,
    ChatInsightRequest,
    ChatRequest,
    ChatResponse,
    SourceRef,
    Thesis,
)
from backend.storage import StorageError, append_changelog, load_thesis, save_source_text, save_thesis
from backend.thesis_chat import interrogate_thesis_chat

router = APIRouter(prefix="/api/theses", tags=["chat"])


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load(slug: str) -> Thesis:
    try:
        return load_thesis(slug)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{slug}/chat", response_model=ChatResponse)
def post_thesis_chat(slug: str, payload: ChatRequest) -> ChatResponse:
    thesis = _load(slug)
    consume_hosted_run()
    try:
        return interrogate_thesis_chat(thesis, payload.message, payload.history)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/{slug}/chat-insight", response_model=Thesis)
def post_chat_insight(slug: str, payload: ChatInsightRequest) -> Thesis:
    thesis = _load(slug)
    summary = payload.summary.strip()
    if not summary:
        raise HTTPException(status_code=400, detail="Insight summary cannot be empty")
    now = _now()
    source_id = f"chat-{now.replace(':', '').replace('-', '')[-12:]}"
    source = SourceRef(
        id=source_id,
        title="Chat insight",
        author="ThesisOS Interrogate",
        source_type="research",
        date=now[:10],
        stance="refines",
        summary=summary[:800],
    )
    updated = thesis.model_copy(update={"sources": [*thesis.sources, source], "updated_at": now})
    save_thesis(updated)
    save_source_text(slug, f"{source_id}.txt", summary + "\n")
    append_changelog(
        slug,
        ChangelogEntry(
            ts=now,
            actor="chat",
            action="chat_insight_saved",
            summary=summary[:240],
        ),
    )
    return updated
