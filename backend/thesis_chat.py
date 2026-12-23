"""Scoped thesis interrogation with a bounded tool loop. No disk I/O."""

from __future__ import annotations

import json
from typing import Any

from backend.llm import (
    LLMError,
    _completion_kwargs,
    _parse_json_content,
    _short_error,
    effective_settings,
    is_demo_mode,
)
from backend.models import ChatMessage, ChatResponse, ChatToolCall, Thesis
from backend.risk_engine import thesis_risk_summary
from backend.tools.registry import ToolRegistry, get_registry

ALLOWED_TOOLS = ("web_search", "get_ticker_snapshot", "get_pair_stats")
MAX_TOOL_ROUNDS = 3

_SYSTEM_PROMPT = """You are the ThesisOS interrogation desk for one locked research workspace.
Answer only from the thesis JSON, live ticker snapshots, risk summary, and tool results.
Be concise, institutional, and specific. Cite tickers in uppercase.
If you need a fact you do not have, request tools. After tools return, answer in plain prose.
Never invent prices, yields, or filings.

When you still need tools, return JSON only:
{"tool_calls":[{"tool":"web_search","args":{"query":"..."}},{"tool":"get_ticker_snapshot","args":{"ticker":"TLT"}},{"tool":"get_pair_stats","args":{"ticker":"TLT","benchmark":"IEF"}}]}

When you can answer, return JSON only:
{"reply":"..."}
"""


def _tool_query(name: str, args: dict[str, Any]) -> str:
    if name == "web_search":
        return str(args.get("query") or "")
    if name == "get_ticker_snapshot":
        return str(args.get("ticker") or "")
    if name == "get_pair_stats":
        ticker = str(args.get("ticker") or "")
        benchmark = str(args.get("benchmark") or "SPY")
        return f"{ticker} vs {benchmark}"
    return json.dumps(args, ensure_ascii=False)


def _summarize_tool(name: str, result: Any) -> str:
    if isinstance(result, dict):
        if name == "get_ticker_snapshot":
            price = result.get("price")
            ret = result.get("return_6m_pct")
            return f"{result.get('ticker')} price {price} · 6M {ret}%"
        if name == "get_pair_stats":
            return (
                f"{result.get('ticker')}/{result.get('benchmark')} "
                f"corr {result.get('correlation')} beta {result.get('beta')}"
            )
        if name == "web_search":
            hits = result.get("results") if "results" in result else result
            if isinstance(hits, list):
                return f"{len(hits)} search hits"
    if isinstance(result, list):
        if name == "web_search":
            titles = [str(item.get("title") or item.get("url") or "") for item in result[:3] if isinstance(item, dict)]
            return "; ".join(title for title in titles if title) or f"{len(result)} search hits"
        return f"{len(result)} results"
    text = str(result)
    return text[:180]


def _safe_call(registry: ToolRegistry, name: str, args: dict[str, Any]) -> tuple[Any, str]:
    if name not in ALLOWED_TOOLS:
        return {"error": f"Tool {name} is not available in thesis chat"}, f"Rejected tool {name}"
    try:
        result = registry.call_tool(name, args)
        return result, _summarize_tool(name, result)
    except Exception as exc:  # noqa: BLE001 — tool failures stay in the trace
        return {"error": str(exc)}, f"{name} failed: {exc}"


def _snapshots_for(thesis: Thesis, registry: ToolRegistry) -> tuple[list[dict[str, Any]], list[ChatToolCall]]:
    traces: list[ChatToolCall] = []
    snapshots: list[dict[str, Any]] = []
    for position in thesis.positions:
        ticker = position.ticker.strip().upper()
        if not ticker:
            continue
        result, summary = _safe_call(registry, "get_ticker_snapshot", {"ticker": ticker})
        traces.append(ChatToolCall(tool="get_ticker_snapshot", query_or_args=ticker, summary=summary))
        if isinstance(result, dict):
            snapshots.append(result)
    return snapshots, traces


def build_chat_context(thesis: Thesis, registry: ToolRegistry | None = None) -> tuple[str, list[ChatToolCall]]:
    tools = registry or get_registry()
    snapshots, traces = _snapshots_for(thesis, tools)
    risk = thesis_risk_summary(thesis)
    payload = {
        "thesis": thesis.model_dump(),
        "ticker_snapshots": snapshots,
        "risk_summary": risk,
    }
    return json.dumps(payload, ensure_ascii=False, default=str), traces


def _demo_reply(thesis: Thesis, message: str, snapshots: list[dict[str, Any]]) -> str:
    tickers = ", ".join(position.ticker for position in thesis.positions) or "no tickers"
    lowered = message.lower()
    snapshot_bits = []
    for item in snapshots:
        snapshot_bits.append(
            f"{item.get('ticker')} last {item.get('price')} (6M {item.get('return_6m_pct')}%)"
        )
    tape = "; ".join(snapshot_bits) if snapshot_bits else "Live snapshots unavailable in this run."
    if "bear" in lowered:
        return (
            f"Demo interrogation of {thesis.title}. Strongest bear case on file: {thesis.contrarian_view} "
            f"Tape: {tape}."
        )
    if "liquid" in lowered or "crowd" in lowered:
        return (
            f"Demo interrogation of {thesis.title}. Liquidity and crowding sit in the pre-mortem: "
            f"{thesis.pre_mortem or thesis.contrarian_view} Expression tickers: {tickers}. Tape: {tape}."
        )
    legs = []
    for position in thesis.positions:
        legs.append(
            f"{position.ticker} {position.direction} {position.leg_type}: {position.rationale or position.role}"
        )
    return (
        f"Demo interrogation of {thesis.title}. Core thesis: {thesis.core_thesis} "
        f"Legs: {'; '.join(legs) or tickers}. Tape: {tape}."
    )


def _coerce_tool_calls(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw = payload.get("tool_calls") or payload.get("tools") or []
    if not isinstance(raw, list):
        return []
    calls: list[dict[str, Any]] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = str(item.get("tool") or item.get("name") or "").strip()
        args = item.get("args") or item.get("arguments") or item.get("query_or_args") or {}
        if isinstance(args, str):
            if name == "web_search":
                args = {"query": args}
            elif name == "get_ticker_snapshot":
                args = {"ticker": args}
            else:
                args = {"query": args}
        if not isinstance(args, dict):
            args = {}
        if name:
            calls.append({"tool": name, "args": args})
    return calls


def _live_complete(messages: list[dict[str, str]]) -> dict[str, Any]:
    settings = effective_settings()
    try:
        from litellm import completion

        response = completion(
            messages=messages,
            response_format={"type": "json_object"},
            **_completion_kwargs(settings),
        )
        content = response.choices[0].message.content
        if not content:
            raise LLMError("LLM returned empty content")
        return _parse_json_content(content)
    except LLMError:
        raise
    except Exception as exc:  # noqa: BLE001 — live failures must surface
        raise LLMError(f"Live LLM call failed ({settings.model}): {_short_error(exc)}") from exc


def interrogate_thesis_chat(
    thesis: Thesis,
    message: str,
    history: list[ChatMessage],
    registry: ToolRegistry | None = None,
) -> ChatResponse:
    cleaned = message.strip()
    if not cleaned:
        raise LLMError("Chat message cannot be empty")
    tools = registry or get_registry()
    context, seed_traces = build_chat_context(thesis, tools)
    snapshots = []
    try:
        parsed_context = json.loads(context)
        snapshots = list(parsed_context.get("ticker_snapshots") or [])
    except json.JSONDecodeError:
        snapshots = []

    if is_demo_mode():
        extra_traces = list(seed_traces)
        lowered = cleaned.lower()
        if " vs " in lowered or "versus" in lowered or "duration" in lowered:
            tickers = [position.ticker for position in thesis.positions]
            if len(tickers) >= 2:
                result, summary = _safe_call(
                    tools,
                    "get_pair_stats",
                    {"ticker": tickers[0], "benchmark": tickers[1]},
                )
                extra_traces.append(
                    ChatToolCall(
                        tool="get_pair_stats",
                        query_or_args=f"{tickers[0]} vs {tickers[1]}",
                        summary=summary,
                    )
                )
                del result
        if any(token in lowered for token in ("search", "debt", "filing", "news", "compare")):
            query = f"{thesis.title} {cleaned}"[:180]
            result, summary = _safe_call(tools, "web_search", {"query": query, "max_results": 3})
            extra_traces.append(ChatToolCall(tool="web_search", query_or_args=query, summary=summary))
            del result
        return ChatResponse(
            reply=_demo_reply(thesis, cleaned, snapshots if isinstance(snapshots, list) else []),
            tool_calls=extra_traces,
            mode="demo",
            model="demo",
        )

    settings = effective_settings()
    traces = list(seed_traces)
    messages: list[dict[str, str]] = [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": f"Thesis workspace context:\n{context}"},
    ]
    for item in history[-12:]:
        messages.append({"role": item.role, "content": item.content})
    messages.append({"role": "user", "content": cleaned})

    reply = ""
    for _round in range(MAX_TOOL_ROUNDS + 1):
        payload = _live_complete(messages)
        requested = _coerce_tool_calls(payload)
        text_reply = str(payload.get("reply") or "").strip()
        if requested and _round < MAX_TOOL_ROUNDS:
            tool_results = []
            for call in requested[:4]:
                name = call["tool"]
                args = call["args"]
                result, summary = _safe_call(tools, name, args)
                traces.append(
                    ChatToolCall(tool=name, query_or_args=_tool_query(name, args), summary=summary)
                )
                tool_results.append({"tool": name, "args": args, "result": result})
            messages.append({"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)})
            messages.append(
                {
                    "role": "user",
                    "content": "Tool results:\n" + json.dumps(tool_results, ensure_ascii=False, default=str),
                }
            )
            continue
        if text_reply:
            reply = text_reply
            break
        if requested:
            reply = "Tool loop reached the three-round cap. Ask a narrower follow-up if you need another pass."
            break
        reply = json.dumps(payload, ensure_ascii=False)
        break

    if not reply:
        raise LLMError("Live chat returned no reply")
    return ChatResponse(reply=reply, tool_calls=traces, mode="live", model=settings.model)
