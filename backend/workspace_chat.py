"""Simple workspace chat. No disk I/O."""

from __future__ import annotations

from pydantic import BaseModel

from backend.llm import complete_json, current_execution
from backend.models import ChatMessage, Workspace, WorkspaceChatResponse

MAX_HISTORY = 24

_SYSTEM_PROMPT = """You are the ThesisOS workspace assistant.
Answer in concise institutional prose. Do not invent prices, filings, or portfolio weights.
Do not change sizing or overwrite a thesis. If the user asks for a book action, tell them to use the CIO desk.
Return JSON only: {"reply":"..."}
"""


class _Reply(BaseModel):
    reply: str


def reply_workspace_chat(workspace: Workspace, history: list[ChatMessage], message: str) -> WorkspaceChatResponse:
    cleaned = message.strip()
    recent = history[-MAX_HISTORY:]
    transcript = "\n".join(f"{item.role}: {item.content}" for item in recent) or "(empty)"
    user_prompt = (
        f"Workspace: {workspace.title} ({workspace.slug})\n"
        f"History:\n{transcript}\n"
        f"Latest user message:\n{cleaned}"
    )
    snippet = cleaned[:240]
    mock = {
        "reply": (
            f"Demo Mode reply for workspace '{workspace.title}': recorded “{snippet}”. "
            "Add an API key in Settings for a live model."
        )
    }
    result = complete_json(
        purpose="workspace.chat",
        system_prompt=_SYSTEM_PROMPT,
        user_prompt=user_prompt,
        response_model=_Reply,
        mock_override=mock,
    )
    payload = result.data
    reply = payload.reply if isinstance(payload, _Reply) else str(payload.get("reply") or "")
    execution = result.execution or current_execution()
    messages = [
        *history,
        ChatMessage(role="user", content=cleaned),
        ChatMessage(role="assistant", content=reply),
    ]
    return WorkspaceChatResponse(
        messages=messages,
        reply=reply,
        mode=execution.mode,
        model=execution.model,
    )
