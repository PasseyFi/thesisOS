"""Unified CIO Copilot chat and human-approved proposal apply."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.desks.copilot import apply_copilot_proposal, run_copilot_chat
from backend.llm import LLMError, consume_hosted_run
from backend.models import CopilotApplyRequest, CopilotApplyResponse, CopilotChatRequest, CopilotChatResponse
from backend.storage import StorageError

router = APIRouter(prefix="/api/copilot", tags=["copilot"])


@router.post("/chat", response_model=CopilotChatResponse)
def post_copilot_chat(payload: CopilotChatRequest) -> CopilotChatResponse:
    consume_hosted_run()
    try:
        return run_copilot_chat(payload)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@router.post("/apply", response_model=CopilotApplyResponse)
def post_copilot_apply(payload: CopilotApplyRequest) -> CopilotApplyResponse:
    try:
        thesis = apply_copilot_proposal(payload.proposal)
    except PermissionError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return CopilotApplyResponse(thesis=thesis, proposal_id=payload.proposal.id, kind=payload.proposal.kind)
