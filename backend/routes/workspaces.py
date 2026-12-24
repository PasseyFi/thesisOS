"""Named chat workspaces. Persistence goes through storage.py."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from backend.llm import LLMError, consume_hosted_run
from backend.models import (
    Workspace,
    WorkspaceChatRequest,
    WorkspaceChatResponse,
    WorkspaceCreate,
    WorkspaceDetail,
)
from backend.storage import (
    StorageError,
    create_workspace,
    list_workspaces,
    load_workspace,
    load_workspace_messages,
    save_workspace_messages,
)
from backend.workspace_chat import reply_workspace_chat

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def _load(slug: str) -> Workspace:
    try:
        return load_workspace(slug)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("", response_model=list[Workspace])
def get_workspaces() -> list[Workspace]:
    return list_workspaces()


@router.post("", response_model=Workspace)
def post_workspace(payload: WorkspaceCreate) -> Workspace:
    title = payload.title.strip()
    if not title:
        raise HTTPException(status_code=400, detail="Workspace title cannot be empty")
    try:
        return create_workspace(title)
    except StorageError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{slug}", response_model=WorkspaceDetail)
def get_workspace(slug: str) -> WorkspaceDetail:
    workspace = _load(slug)
    try:
        messages = load_workspace_messages(slug)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return WorkspaceDetail(workspace=workspace, messages=messages)


@router.post("/{slug}/chat", response_model=WorkspaceChatResponse)
def post_workspace_chat(slug: str, payload: WorkspaceChatRequest) -> WorkspaceChatResponse:
    workspace = _load(slug)
    message = payload.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Message cannot be empty")
    consume_hosted_run()
    try:
        history = load_workspace_messages(slug)
        result = reply_workspace_chat(workspace, history, message)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    save_workspace_messages(slug, result.messages)
    return result
