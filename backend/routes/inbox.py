"""Inbox routes: ingest, list claims, CIO create/merge/discard."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.desks.analyst import (
    append_merge,
    create_thesis_from_claim,
    discard_claim,
    ingest_source,
    research_topic,
)
from backend.llm import LLMError, consume_hosted_run
from backend.models import (
    InboxClaim,
    IngestRequest,
    IngestResult,
    MergeAppendRequest,
    ResearchMemo,
    ResearchRequest,
    Thesis,
)
from backend.storage import StorageError, list_inbox_claims, load_inbox_claim

router = APIRouter(prefix="/api", tags=["inbox"])


@router.post("/ingest", response_model=IngestResult)
def post_ingest(payload: IngestRequest) -> IngestResult:
    if not payload.text.strip():
        raise HTTPException(status_code=400, detail="Source text is empty")
    consume_hosted_run()
    try:
        return ingest_source(payload.text, payload.meta)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.get("/inbox", response_model=list[InboxClaim])
def get_inbox() -> list[InboxClaim]:
    return list_inbox_claims()


@router.get("/inbox/{claim_id}", response_model=InboxClaim)
def get_inbox_claim(claim_id: str) -> InboxClaim:
    try:
        return load_inbox_claim(claim_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/inbox/{claim_id}/apply", response_model=Thesis)
@router.post("/inbox/{claim_id}/create", response_model=Thesis)
def post_create_claim(claim_id: str) -> Thesis:
    try:
        return create_thesis_from_claim(claim_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/inbox/{claim_id}/merge", response_model=Thesis)
def post_merge_claim(claim_id: str, payload: MergeAppendRequest) -> Thesis:
    try:
        return append_merge(claim_id, payload)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/inbox/{claim_id}/discard", response_model=InboxClaim)
def post_discard_claim(claim_id: str) -> InboxClaim:
    try:
        return discard_claim(claim_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/research", response_model=ResearchMemo)
def post_research(payload: ResearchRequest) -> ResearchMemo:
    query = payload.query.strip()
    if not query:
        raise HTTPException(status_code=400, detail="query is required")
    try:
        return research_topic(query)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
