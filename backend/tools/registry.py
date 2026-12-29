"""Unified tool registry: built-in Python tools plus optional external MCP."""

from __future__ import annotations

from typing import Any, Callable

from backend.tools.market_data import (
    evaluate_driver_formula,
    evaluate_price_rule_values,
    get_financials,
    get_pair_stats,
    get_ticker_snapshot,
)
from backend.tools.mcp_client import McpClient
from backend.tools.web_search import search_web

ToolFn = Callable[..., Any]

_BUILTIN_SPECS: list[dict[str, Any]] = [
    {
        "name": "web_search",
        "description": "Search the public web for peer universes, filings, and news. Use this before naming a peer set.",
        "source": "builtin",
        "schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search query"},
                "max_results": {"type": "integer", "description": "Maximum hits", "default": 5},
            },
            "required": ["query"],
        },
    },
    {
        "name": "get_ticker_snapshot",
        "description": "Live compact snapshot: last price, 6-month return, 52-week range, market cap, forward P/E, debt/equity.",
        "source": "builtin",
        "schema": {
            "type": "object",
            "properties": {"ticker": {"type": "string", "description": "Listed ticker or macro alias"}},
            "required": ["ticker"],
        },
    },
    {
        "name": "get_financials",
        "description": (
            "Structured fundamentals from yfinance: market_cap, total_debt, total_cash, net_debt, ebitda, "
            "debt_to_equity, net_debt_to_ebitda, revenue_growth_pct, operating_margin_pct, free_cash_flow. "
            "Missing fields are null."
        ),
        "source": "builtin",
        "schema": {
            "type": "object",
            "properties": {"ticker": {"type": "string", "description": "Listed ticker"}},
            "required": ["ticker"],
        },
    },
    {
        "name": "get_pair_stats",
        "description": "Six-month correlation, beta, and relative return of one ticker versus a benchmark or hedge candidate.",
        "source": "builtin",
        "schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "benchmark": {"type": "string", "default": "SPY"},
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "evaluate_driver_formula",
        "description": (
            "Evaluate a yfinance-fetchable driver formula (TICKER, A,B overlay, or A/B ratio) and return last "
            "values and 6-month change. Never returns raw OHLCV candles."
        ),
        "source": "builtin",
        "schema": {
            "type": "object",
            "properties": {
                "formula": {
                    "type": "string",
                    "description": "Ticker, comma overlay, or A/B ratio such as CRWV/NBIS",
                }
            },
            "required": ["formula"],
        },
    },
    {
        "name": "evaluate_price_rule",
        "description": "Deterministic Watchtower price-rule evaluation. Not used for Copilot research.",
        "source": "builtin",
        "schema": {
            "type": "object",
            "properties": {
                "ticker": {"type": "string"},
                "operator": {"type": "string", "enum": ["lt", "gt", "pct_below_high"]},
                "threshold": {"type": "number"},
                "days": {"type": "integer", "default": 1},
            },
            "required": ["ticker", "operator", "threshold"],
        },
    },
]


class ToolRegistry:
    def __init__(self) -> None:
        self._mcp = McpClient()
        self._builtin: dict[str, ToolFn] = {
            "web_search": lambda query, max_results=5: [
                item.model_dump() for item in search_web(str(query), int(max_results))
            ],
            "get_ticker_snapshot": lambda ticker: get_ticker_snapshot(str(ticker)).model_dump(),
            "get_financials": lambda ticker: get_financials(str(ticker)).model_dump(),
            "get_pair_stats": lambda ticker, benchmark="SPY": get_pair_stats(
                str(ticker), str(benchmark)
            ).model_dump(),
            "evaluate_driver_formula": lambda formula: evaluate_driver_formula(str(formula)).model_dump(),
            "evaluate_price_rule": lambda ticker, operator, threshold, days=1: evaluate_price_rule_values(
                str(ticker), str(operator), float(threshold), int(days)
            ),
        }

    def list_tools(self) -> list[dict[str, Any]]:
        tools = [dict(item) for item in _BUILTIN_SPECS]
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
