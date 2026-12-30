"""Read-only catalog of ThesisOS agents, prompts, and allowed tools."""

from __future__ import annotations

from backend.desks.copilot import ALLOWED_TOOLS as COPILOT_TOOLS
from backend.desks.prompts import load_desk_prompt
from backend.models import AgentCard, AgentTool
from backend.thesis_chat import ALLOWED_TOOLS as THESIS_CHAT_TOOLS
from backend.tools.registry import get_registry

RESEARCH_TOOLS = ("web_search", "get_ticker_snapshot", "get_pair_stats")
WATCHTOWER_TOOLS = ("evaluate_price_rule",)


def _tool_index() -> dict[str, AgentTool]:
    rows: dict[str, AgentTool] = {}
    for item in get_registry().list_tools():
        name = str(item.get("name") or "")
        if not name:
            continue
        source = str(item.get("source") or "builtin")
        if source not in {"builtin", "python", "mcp"}:
            source = "mcp" if source != "builtin" else "builtin"
        rows[name] = AgentTool(
            name=name,
            description=str(item.get("description") or ""),
            source="mcp" if source == "mcp" else "builtin",
        )
    rows["evaluate_price_rule"] = AgentTool(
        name="evaluate_price_rule",
        description=(
            "Deterministic Observables agent price-rule evaluation in Python via yfinance. "
            "Raw OHLCV candles never enter an LLM prompt."
        ),
        source="python",
    )
    return rows


def _tools(names: tuple[str, ...] | list[str], index: dict[str, AgentTool]) -> list[AgentTool]:
    selected: list[AgentTool] = []
    for name in names:
        tool = index.get(name)
        if tool is not None:
            selected.append(tool)
        else:
            selected.append(AgentTool(name=name, description="", source="builtin"))
    return selected


def list_agents() -> list[AgentCard]:
    index = _tool_index()
    mcp_tools = [tool for tool in index.values() if tool.source == "mcp"]
    research_tools = _tools(RESEARCH_TOOLS, index) + mcp_tools
    return [
        AgentCard(
            id="copilot",
            name="Copilot agent",
            role="Context-aware research agent. Calls tools, drafts a thesis, and proposes updates for CIO approval.",
            prompt=load_desk_prompt("copilot.md"),
            tools=_tools(COPILOT_TOOLS, index),
        ),
        AgentCard(
            id="analyst",
            name="Analyst agent",
            role="Extracts candidate theses from source material and aggregates related extracts into baskets.",
            prompt=load_desk_prompt("analyst.md"),
            tools=[],
        ),
        AgentCard(
            id="research",
            name="Research agent",
            role="Builds the investment case: expression, bear case, observables, and a supporting driver chart.",
            prompt=load_desk_prompt("research.md"),
            tools=research_tools,
        ),
        AgentCard(
            id="red_team",
            name="Red team agent",
            role="Attacks a thesis for crowding, positioning, and priced-in risk. Returns a report; does not overwrite the thesis.",
            prompt=load_desk_prompt("red_team.md"),
            tools=[],
        ),
        AgentCard(
            id="risk_pm",
            name="Risk/PM agent",
            role="Evaluates a thesis against the book: overlap, cash, and sizing guidance. Never mutates portfolio weights.",
            prompt=load_desk_prompt("risk_pm.md"),
            tools=[],
        ),
        AgentCard(
            id="watchtower",
            name="Observables agent",
            role="Checks locked observables. Price rules run in Python; qualitative checks use the research record.",
            prompt=load_desk_prompt("watchtower.md"),
            tools=_tools(WATCHTOWER_TOOLS, index),
        ),
        AgentCard(
            id="thesis_chat",
            name="Interrogation agent",
            role="Answers questions about one locked thesis using the dossier, live snapshots, and a bounded tool loop.",
            prompt=load_desk_prompt("thesis_chat.md"),
            tools=_tools(THESIS_CHAT_TOOLS, index),
        ),
        AgentCard(
            id="workspace",
            name="Chat thread agent",
            role="Saved workspace chat. Separate from the Copilot agent. No tools, and it cannot change a thesis or the book.",
            prompt=load_desk_prompt("workspace.md"),
            tools=[],
        ),
    ]
