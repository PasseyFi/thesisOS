"""Aggregated-thesis routes: run clustering, list the book, CIO triage."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.desks.analyst import (
    aggregate_extracted_claims,
    append_aggregated_merge,
    create_thesis_from_aggregated_claim,
    discard_aggregated_claim,
)
from backend.llm import LLMError, consume_hosted_run
from backend.models import (
    AggregatedClaim,
    AggregationBook,
    AggregationResult,
    MergeAppendRequest,
    Thesis,
)
from backend.storage import StorageError, load_aggregation_book

router = APIRouter(prefix="/api", tags=["aggregation"])


@router.get("/aggregation", response_model=AggregationBook)
def get_aggregation() -> AggregationBook:
    return load_aggregation_book()


@router.post("/aggregation/run", response_model=AggregationResult)
def post_aggregation_run() -> AggregationResult:
    consume_hosted_run()
    try:
        return aggregate_extracted_claims()
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/aggregation/{claim_id}/create", response_model=Thesis)
def post_create_aggregated_claim(claim_id: str) -> Thesis:
    try:
        return create_thesis_from_aggregated_claim(claim_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/aggregation/{claim_id}/merge", response_model=Thesis)
def post_merge_aggregated_claim(claim_id: str, payload: MergeAppendRequest) -> Thesis:
    try:
        return append_aggregated_merge(claim_id, payload)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/aggregation/{claim_id}/discard", response_model=AggregatedClaim)
def post_discard_aggregated_claim(claim_id: str) -> AggregatedClaim:
    try:
        return discard_aggregated_claim(claim_id)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
