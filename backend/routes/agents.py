"""Read-only agent catalog."""

from __future__ import annotations

from fastapi import APIRouter

from backend.desks.catalog import list_agents
from backend.models import AgentCard

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("", response_model=list[AgentCard])
def get_agents() -> list[AgentCard]:
    return list_agents()
