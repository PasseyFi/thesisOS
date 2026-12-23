"""Unified tool registry: built-in Python tools plus optional external MCP."""

from __future__ import annotations

from typing import Any, Callable

from backend.tools.market_data import (
    evaluate_price_rule_values,
    get_pair_stats,
    get_ticker_snapshot,
)
from backend.tools.mcp_client import McpClient
from backend.tools.web_search import search_web

ToolFn = Callable[..., Any]


class ToolRegistry:
    def __init__(self) -> None:
        self._mcp = McpClient()
        self._builtin: dict[str, ToolFn] = {
            "web_search": lambda query, max_results=5: [
                item.model_dump() for item in search_web(str(query), int(max_results))
            ],
            "get_ticker_snapshot": lambda ticker: get_ticker_snapshot(str(ticker)).model_dump(),
            "get_pair_stats": lambda ticker, benchmark="SPY": get_pair_stats(
                str(ticker), str(benchmark)
            ).model_dump(),
            "evaluate_price_rule": lambda ticker, operator, threshold, days=1: evaluate_price_rule_values(
                str(ticker), str(operator), float(threshold), int(days)
            ),
        }

    def list_tools(self) -> list[dict[str, Any]]:
        tools = [
            {"name": "web_search", "description": "Search the public web", "source": "builtin"},
            {"name": "get_ticker_snapshot", "description": "Live ticker snapshot", "source": "builtin"},
            {"name": "get_pair_stats", "description": "Pair stats versus a benchmark", "source": "builtin"},
            {
                "name": "evaluate_price_rule",
                "description": "Deterministic price-rule evaluation",
                "source": "builtin",
            },
        ]
        tools.extend(self._mcp.list_tools())
        return tools

    def call_tool(self, name: str, args: dict[str, Any] | None = None) -> Any:
        payload = args or {}
        if name in self._builtin:
            return self._builtin[name](**payload)
        return self._mcp.call_tool(name, payload)

    @property
    def warnings(self) -> list[str]:
        self._mcp.list_tools()
        return list(self._mcp.warnings)


_REGISTRY: ToolRegistry | None = None


def get_registry() -> ToolRegistry:
    global _REGISTRY
    if _REGISTRY is None:
        _REGISTRY = ToolRegistry()
    return _REGISTRY


def reset_registry() -> None:
    global _REGISTRY
    if _REGISTRY is not None:
        _REGISTRY._mcp.reset()
    _REGISTRY = None
