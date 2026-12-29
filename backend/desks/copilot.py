"""CIO Copilot: context-aware multi-step research loop with typed proposals.

The desk may call tools and draft proposals. It never mutates a thesis or
portfolio until the CIO applies a proposal through the Copilot apply route.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any

from backend.desks.prompts import load_desk_prompt
from backend.llm import (
    LLMError,
    _completion_kwargs,
    _parse_json_content,
    _short_error,
    effective_settings,
    is_demo_mode,
    live_completion,
)
from backend.models import (
    ChangelogEntry,
    ChatMessage,
    CopilotChatRequest,
    CopilotChatResponse,
    CopilotCreateThesisDraft,
    CopilotProposal,
    CopilotResearchNoteDraft,
    CopilotToolTrace,
    CopilotUpdateThesisDraft,
    ExpressionStrategy,
    Observable,
    Position,
    SourceRef,
    Thesis,
    ThesisChartSpec,
)
from backend.risk_engine import compute_portfolio_risk, thesis_risk_summary
from backend.storage import (
    StorageError,
    append_changelog,
    ensure_thesis_workspace,
    list_theses,
    load_portfolio,
    load_thesis,
    save_source_text,
    save_thesis,
    slug_taken,
)
from backend.tools.registry import ToolRegistry, get_registry

ALLOWED_TOOLS = (
    "web_search",
    "get_ticker_snapshot",
    "get_financials",
    "get_pair_stats",
    "evaluate_driver_formula",
)
MAX_TOOL_ITERATIONS = 8
_SCREEN_TOKENS = (
    "screen",
    "peer",
    "hedge",
    "long/short",
    "long-short",
    "long short",
    "pair",
    "debt",
    "neocloud",
    "compare",
    "leverage",
    "credit spread",
)
_NEOCLOUD_PEERS = ("CRWV", "NBIS", "IREN", "CIFR")
_TICKER_RE = re.compile(r"\b[A-Z]{1,5}\b")
_PAIR_RE = re.compile(
    r"long\s+`?([A-Z]{1,5})`?.{0,80}short\s+`?([A-Z]{1,5})`?",
    re.IGNORECASE | re.DOTALL,
)


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    slug = slug[:72].strip("-")
    return slug or "copilot-thesis"


def _unique_slug(base: str) -> str:
    stem = (base or "copilot-thesis")[:63].strip("-") or "copilot-thesis"
    for _attempt in range(12):
        slug = f"{stem}-{uuid.uuid4().hex[:8]}"
        if not slug_taken(slug):
            return slug
    raise RuntimeError("Could not allocate a unique thesis slug")


def _fmt(value: object, digits: int = 2) -> str:
    if value is None:
        return "n/a"
    try:
        number = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return str(value)
    if abs(number) >= 1_000_000_000:
        return f"{number / 1_000_000_000:.{digits}f}B"
    if abs(number) >= 1_000_000:
        return f"{number / 1_000_000:.{digits}f}M"
    return f"{number:.{digits}f}"


def _tool_query(name: str, args: dict[str, Any]) -> str:
    if name == "web_search":
        return str(args.get("query") or "")
    if name in {"get_ticker_snapshot", "get_financials"}:
        return str(args.get("ticker") or "")
    if name == "get_pair_stats":
        ticker = str(args.get("ticker") or "")
        benchmark = str(args.get("benchmark") or "SPY")
        return f"{ticker} vs {benchmark}"
    if name == "evaluate_driver_formula":
        return str(args.get("formula") or "")
    return json.dumps(args, ensure_ascii=False)


def _summarize_tool(name: str, result: Any) -> str:
    if isinstance(result, dict):
        if result.get("error") and name != "web_search":
            return str(result.get("error"))[:180]
        if name == "get_ticker_snapshot":
            return f"{result.get('ticker')} price {result.get('price')} · 6M {result.get('return_6m_pct')}%"
        if name == "get_financials":
            return (
                f"{result.get('ticker')} ND/EBITDA {_fmt(result.get('net_debt_to_ebitda'))} · "
                f"D/E {_fmt(result.get('debt_to_equity'))} · FCF {_fmt(result.get('free_cash_flow'))}"
            )
        if name == "get_pair_stats":
            return (
                f"{result.get('ticker')}/{result.get('benchmark')} "
                f"corr {result.get('correlation_6m')} beta {result.get('beta_6m')}"
            )
        if name == "evaluate_driver_formula":
            return f"{result.get('formula')} last {result.get('last')} · 6M {result.get('return_6m_pct')}%"
        if name == "web_search":
            hits = result.get("results") if "results" in result else result
            if isinstance(hits, list):
                return f"{len(hits)} search hits"
    if isinstance(result, list):
        if name == "web_search":
            titles = [str(item.get("title") or item.get("url") or "") for item in result[:3] if isinstance(item, dict)]
            return "; ".join(title for title in titles if title) or f"{len(result)} search hits"
        return f"{len(result)} results"
    return str(result)[:180]


def _safe_call(registry: ToolRegistry, name: str, args: dict[str, Any]) -> tuple[Any, str]:
    if name not in ALLOWED_TOOLS:
        return {"error": f"Tool {name} is not available to Copilot"}, f"Rejected tool {name}"
    try:
        result = registry.call_tool(name, args)
        return result, _summarize_tool(name, result)
    except Exception as exc:  # noqa: BLE001 — tool failures stay in the trace
        return {"error": str(exc)}, f"{name} failed: {exc}"


def _run_tool(
    registry: ToolRegistry,
    traces: list[CopilotToolTrace],
    name: str,
    args: dict[str, Any],
) -> Any:
    if len(traces) >= MAX_TOOL_ITERATIONS:
        return {"error": "Tool loop reached the iteration cap"}
    result, summary = _safe_call(registry, name, args)
    traces.append(
        CopilotToolTrace(
            step=len(traces) + 1,
            tool=name,
            args_summary=_tool_query(name, args),
            result_summary=summary,
        )
    )
    return result


def _wants_screen(message: str) -> bool:
    lowered = message.lower()
    return any(token in lowered for token in _SCREEN_TOKENS)


def _peer_tickers(message: str, search_hits: Any) -> list[str]:
    found: list[str] = []
    blob = message.upper()
    if isinstance(search_hits, list):
        blob += " " + " ".join(
            f"{item.get('title', '')} {item.get('snippet', '')} {item.get('url', '')}"
            for item in search_hits
            if isinstance(item, dict)
        ).upper()
    for ticker in _NEOCLOUD_PEERS:
        if ticker in blob or "NEOCLOUD" in message.upper() or "CREDIT SPREAD" in message.upper():
            if ticker not in found:
                found.append(ticker)
    for match in _TICKER_RE.findall(message.upper()):
        if match in {"THE", "AND", "FOR", "USD", "ETF", "CEO", "AI"}:
            continue
        if match not in found and len(match) >= 2:
            found.append(match)
        if len(found) >= 4:
            break
    if len(found) < 2:
        for ticker in _NEOCLOUD_PEERS:
            if ticker not in found:
                found.append(ticker)
            if len(found) >= 4:
                break
    return found[:4]


def _rank_pair(financials: list[dict[str, Any]]) -> tuple[str, str]:
    scored: list[tuple[float, str]] = []
    for row in financials:
        ticker = str(row.get("ticker") or "")
        leverage = row.get("net_debt_to_ebitda")
        if leverage is None:
            leverage = row.get("debt_to_equity")
        try:
            score = float(leverage) if leverage is not None else 9999.0
        except (TypeError, ValueError):
            score = 9999.0
        if ticker:
            scored.append((score, ticker))
    scored.sort(key=lambda item: item[0])
    if len(scored) >= 2:
        return scored[0][1], scored[-1][1]
    return "NBIS", "CRWV"


def _comparison_table(financials: list[dict[str, Any]], snapshots: dict[str, dict[str, Any]]) -> str:
    lines = [
        "| Ticker | Mkt cap | Net debt | ND/EBITDA | D/E | Rev growth | Op margin | FCF | 6M return |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in financials:
        ticker = str(row.get("ticker") or "")
        snap = snapshots.get(ticker) or {}
        lines.append(
            "| "
            + " | ".join(
                [
                    ticker,
                    _fmt(row.get("market_cap")),
                    _fmt(row.get("net_debt")),
                    _fmt(row.get("net_debt_to_ebitda")),
                    _fmt(row.get("debt_to_equity")),
                    _fmt(row.get("revenue_growth_pct")),
                    _fmt(row.get("operating_margin_pct")),
                    _fmt(row.get("free_cash_flow")),
                    _fmt(snap.get("return_6m_pct")),
                ]
            )
            + " |"
        )
    return "\n".join(lines)


def _create_draft(primary: str, hedge: str, table: str) -> CopilotCreateThesisDraft:
    formula = f"{primary}/{hedge}"
    return CopilotCreateThesisDraft(
        title=f"{primary} / {hedge} neocloud credit-spread pair",
        market="AI / Neoclouds",
        category="AI / Neoclouds",
        core_thesis=(
            f"If credit spreads widen, the lower-leverage neocloud {primary} should outperform the "
            f"higher-leverage peer {hedge}. The pair isolates balance-sheet quality inside the same GPU-cloud theme."
        ),
        contrarian_view=(
            f"{hedge} can refinance cheaply or win a hyperscaler contract that overwhelms the leverage gap, "
            f"and {primary} can re-rate lower if utilization slips."
        ),
        stance="relative_value",
        timeframe="6-12 months",
        theme_tags=["ai-capex", "neocloud", "credit"],
        positions=[
            Position(
                ticker=primary,
                direction="long",
                leg_type="primary",
                role="lower-leverage primary",
                rationale="Lowest live leverage in the screened peer set.",
                category="stock",
            ),
            Position(
                ticker=hedge,
                direction="short",
                leg_type="hedge",
                role="higher-leverage hedge",
                rationale="Highest live leverage; hedge isolates credit-spread beta.",
                category="stock",
            ),
        ],
        thesis_chart=ThesisChartSpec(
            title=f"{primary} / {hedge}",
            formula=formula,
            rebase=True,
            note="Relative strength of the long/short credit-spread pair.",
        ),
        observables=[
            Observable(
                id="copilot-entry-spread",
                kind="entry",
                description=f"{formula} holds above its 6-month relative trend while credit spreads stay wide.",
                rule_type="qualitative",
            ),
            Observable(
                id="copilot-inv-leverage",
                kind="invalidation",
                description=f"{hedge} net leverage falls through {primary}, closing the balance-sheet gap.",
                rule_type="qualitative",
            ),
        ],
        expression_strategy=ExpressionStrategy(
            structure="long_short_pair",
            rationale=f"Long {primary} versus short {hedge} on relative leverage.",
            hedge_rationale=f"Short {hedge} hedges GPU-cloud beta and isolates the credit-spread factor.",
        ),
    )


def _update_draft(slug: str, primary: str, hedge: str) -> CopilotUpdateThesisDraft:
    return CopilotUpdateThesisDraft(
        slug=slug,
        add_positions=[
            Position(
                ticker=hedge,
                direction="short",
                leg_type="hedge",
                role="copilot hedge leg",
                rationale=f"Hedge {primary} with short {hedge} on relative leverage.",
                category="stock",
            )
        ],
        thesis_chart=ThesisChartSpec(
            title=f"{primary} / {hedge}",
            formula=f"{primary}/{hedge}",
            rebase=True,
            note="Copilot pair driver.",
        ),
        add_observables=[
            Observable(
                id=f"{slug}-copilot-hedge",
                kind="confirmation",
                description=f"{primary}/{hedge} relative strength confirms the hedge is working.",
                rule_type="qualitative",
            )
        ],
    )


def build_copilot_context(request: CopilotChatRequest, registry: ToolRegistry) -> dict[str, Any]:
    context_type = request.context_type
    context_id = (request.context_id or "").strip()
    payload: dict[str, Any] = {"context_type": context_type, "context_id": context_id or None}
    if context_type == "thesis":
        if not context_id:
            raise LLMError("Thesis context requires context_id")
        try:
            thesis = load_thesis(context_id)
        except StorageError as exc:
            raise LLMError(str(exc)) from exc
        snapshots = []
        for position in thesis.positions:
            ticker = position.ticker.strip().upper()
            if not ticker:
                continue
            result, _summary = _safe_call(registry, "get_ticker_snapshot", {"ticker": ticker})
            if isinstance(result, dict):
                snapshots.append(result)
        payload.update(
            {
                "thesis": thesis.model_dump(),
                "observables": [item.model_dump() for item in thesis.observables],
                "ticker_snapshots": snapshots,
                "risk_summary": thesis_risk_summary(thesis),
                "locked": thesis.locked,
            }
        )
        return payload
    if context_type == "portfolio":
        portfolio = load_portfolio()
        report = compute_portfolio_risk(list_theses(), portfolio)
        payload.update(
            {
                "portfolio": portfolio.model_dump(),
                "vol_targeting": {
                    "portfolio_vol_pct": report.portfolio_vol_pct,
                    "target_vol_pct": report.target_vol_pct,
                    "gross_exposure_pct": report.gross_exposure_pct,
                    "net_exposure_pct": report.net_exposure_pct,
                    "cash_pct": report.cash_pct,
                },
                "correlation_warnings": [item.model_dump() for item in report.high_corr_pairs],
                "stress_tests": [item.model_dump() for item in report.stress_tests],
                "warnings": report.warnings,
                "positions": [item.model_dump() for item in report.positions],
            }
        )
        return payload
    payload["book"] = [
        {"slug": thesis.slug, "title": thesis.title, "status": thesis.status, "tickers": [p.ticker for p in thesis.positions]}
        for thesis in list_theses()
        if thesis.status in {"active", "watching", "candidate"}
    ]
    return payload


def _demo_screen(
    request: CopilotChatRequest,
    registry: ToolRegistry,
    traces: list[CopilotToolTrace],
) -> CopilotChatResponse:
    query = request.message.strip()[:180] or "neocloud GPU cloud peers debt leverage"
    if "neocloud" not in query.lower() and "credit" not in query.lower():
        query = f"neocloud GPU cloud peers {query}"[:180]
    hits = _run_tool(registry, traces, "web_search", {"query": query, "max_results": 5})
    peers = _peer_tickers(request.message, hits)
    financials: list[dict[str, Any]] = []
    snapshots: dict[str, dict[str, Any]] = {}
    for ticker in peers:
        if len(traces) >= MAX_TOOL_ITERATIONS - 2:
            break
        row = _run_tool(registry, traces, "get_financials", {"ticker": ticker})
        if isinstance(row, dict):
            financials.append(row)
    primary, hedge = _rank_pair(financials)
    if len(traces) < MAX_TOOL_ITERATIONS:
        _run_tool(registry, traces, "get_pair_stats", {"ticker": primary, "benchmark": hedge})
    if len(traces) < MAX_TOOL_ITERATIONS:
        _run_tool(registry, traces, "evaluate_driver_formula", {"formula": f"{primary}/{hedge}"})
    table = _comparison_table(financials, snapshots)
    reply = (
        f"Demo Copilot screened the peer set with live tools rather than memory.\n\n"
        f"{table}\n\n"
        f"**Primary:** long `{primary}` — lowest available leverage in the screen.\n\n"
        f"**Hedge:** short `{hedge}` — highest available leverage, used to isolate credit-spread beta.\n\n"
        f"Approve the proposal card to open a watching thesis. Nothing is written until you apply it."
    )
    proposals = [
        CopilotProposal(
            id="create-neocloud-pair",
            kind="create_thesis",
            title="Create thesis",
            summary=f"Open a watching Long/Short thesis: long {primary} / short {hedge}.",
            create_thesis=_create_draft(primary, hedge, table),
        )
    ]
    if request.context_type == "thesis" and request.context_id:
        try:
            thesis = load_thesis(request.context_id)
        except StorageError:
            thesis = None
        if thesis is not None and not thesis.locked:
            proposals.append(
                CopilotProposal(
                    id="update-active-thesis",
                    kind="update_thesis",
                    title="Update thesis",
                    summary=f"Add short {hedge} as a hedge leg and a {primary}/{hedge} driver formula.",
                    update_thesis=_update_draft(thesis.slug, primary, hedge),
                )
            )
            proposals.append(
                CopilotProposal(
                    id="save-peer-note",
                    kind="save_research_note",
                    title="Save research note",
                    summary="Save the peer comparison table onto this thesis.",
                    save_research_note=CopilotResearchNoteDraft(
                        slug=thesis.slug,
                        title="Copilot peer screen",
                        summary=f"{table}\n\nPrimary {primary} vs hedge {hedge}.",
                        tickers=[primary, hedge],
                    ),
                )
            )
    return CopilotChatResponse(reply=reply, tool_trace=traces, proposals=proposals, mode="demo", model="demo")


def _demo_reply(request: CopilotChatRequest, context: dict[str, Any], traces: list[CopilotToolTrace], registry: ToolRegistry) -> CopilotChatResponse:
    if _wants_screen(request.message):
        return _demo_screen(request, registry, traces)
    if request.context_type == "thesis" and isinstance(context.get("thesis"), dict):
        thesis = context["thesis"]
        tickers = [str(item.get("ticker")) for item in thesis.get("positions") or [] if item.get("ticker")]
        for ticker in tickers[:3]:
            _run_tool(registry, traces, "get_ticker_snapshot", {"ticker": ticker})
        reply = (
            f"Demo Copilot on {thesis.get('title')}. Core thesis: {thesis.get('core_thesis')} "
            f"Ask me to screen peers by leverage or propose a hedge leg."
        )
        return CopilotChatResponse(reply=reply, tool_trace=traces, proposals=[], mode="demo", model="demo")
    if request.context_type == "portfolio":
        vol = (context.get("vol_targeting") or {}).get("portfolio_vol_pct")
        warnings = context.get("correlation_warnings") or []
        reply = (
            f"Demo Copilot on the portfolio book. Current vol is {vol}%. "
            f"{len(warnings)} high-correlation pair(s) are on file. "
            "Ask where the hidden concentration sits, or screen a hedge for the largest sleeve."
        )
        return CopilotChatResponse(reply=reply, tool_trace=traces, proposals=[], mode="demo", model="demo")
    _run_tool(registry, traces, "web_search", {"query": request.message[:180], "max_results": 3})
    reply = (
        "Demo Copilot is in global research mode. Ask me to screen a peer set, compare leverage, "
        "or build a Long/Short thesis from live tools."
    )
    return CopilotChatResponse(reply=reply, tool_trace=traces, proposals=[], mode="demo", model="demo")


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
            elif name in {"get_ticker_snapshot", "get_financials"}:
                args = {"ticker": args}
            elif name == "evaluate_driver_formula":
                args = {"formula": args}
            elif name == "get_pair_stats":
                args = {"ticker": args}
            else:
                args = {"query": args}
        if not isinstance(args, dict):
            args = {}
        if name:
            calls.append({"tool": name, "args": args})
    return calls


def _coerce_proposals(payload: dict[str, Any], context: dict[str, Any]) -> list[CopilotProposal]:
    raw = payload.get("proposals") or []
    if not isinstance(raw, list):
        return []
    proposals: list[CopilotProposal] = []
    locked = bool(context.get("locked"))
    thesis = context.get("thesis") if isinstance(context.get("thesis"), dict) else {}
    default_slug = str(thesis.get("slug") or context.get("context_id") or "")
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            continue
        kind = str(item.get("kind") or "").strip()
        if kind not in {"create_thesis", "update_thesis", "save_research_note"}:
            continue
        if kind == "update_thesis" and locked:
            continue
        try:
            proposal = CopilotProposal.model_validate(
                {
                    "id": str(item.get("id") or f"proposal-{index + 1}"),
                    "kind": kind,
                    "title": str(item.get("title") or kind.replace("_", " ").title()),
                    "summary": str(item.get("summary") or ""),
                    "create_thesis": item.get("create_thesis") or (item.get("payload") if kind == "create_thesis" else None),
                    "update_thesis": item.get("update_thesis") or (item.get("payload") if kind == "update_thesis" else None),
                    "save_research_note": item.get("save_research_note")
                    or (item.get("payload") if kind == "save_research_note" else None),
                }
            )
        except Exception:  # noqa: BLE001 — malformed proposals are dropped
            continue
        if proposal.kind == "update_thesis" and proposal.update_thesis and not proposal.update_thesis.slug:
            proposal = proposal.model_copy(
                update={"update_thesis": proposal.update_thesis.model_copy(update={"slug": default_slug})}
            )
        if proposal.kind == "save_research_note" and proposal.save_research_note and not proposal.save_research_note.slug:
            proposal = proposal.model_copy(
                update={"save_research_note": proposal.save_research_note.model_copy(update={"slug": default_slug})}
            )
        proposals.append(proposal)
    return proposals


def _live_complete(messages: list[dict[str, str]]) -> dict[str, Any]:
    settings = effective_settings()
    try:
        response = live_completion(
            messages=messages,
            response_format={"type": "json_object"},
            **_completion_kwargs(settings),
        )
        content = response.choices[0].message.content
        return _parse_json_content(content)
    except LLMError:
        raise
    except Exception as exc:  # noqa: BLE001 — live failures must surface
        raise LLMError(f"Live LLM call failed ({settings.model}): {_short_error(exc)}") from exc


def run_copilot_chat(
    request: CopilotChatRequest,
    registry: ToolRegistry | None = None,
) -> CopilotChatResponse:
    cleaned = request.message.strip()
    if not cleaned:
        raise LLMError("Chat message cannot be empty")
    tools = registry or get_registry()
    context = build_copilot_context(request, tools)
    traces: list[CopilotToolTrace] = []

    if is_demo_mode():
        return _demo_reply(request, context, traces, tools)

    settings = effective_settings()
    system_prompt = load_desk_prompt("copilot.md")
    tool_catalog = [
        {"name": item["name"], "description": item["description"], "schema": item.get("schema")}
        for item in tools.list_tools()
        if item.get("name") in ALLOWED_TOOLS
    ]
    messages: list[dict[str, str]] = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": (
                "Workspace context:\n"
                + json.dumps(context, ensure_ascii=False, default=str)
                + "\n\nAvailable tools:\n"
                + json.dumps(tool_catalog, ensure_ascii=False)
            ),
        },
    ]
    for item in request.history[-12:]:
        messages.append({"role": item.role, "content": item.content})
    messages.append({"role": "user", "content": cleaned})

    reply = ""
    proposals: list[CopilotProposal] = []
    for _round in range(MAX_TOOL_ITERATIONS):
        payload = _live_complete(messages)
        requested = _coerce_tool_calls(payload)
        text_reply = str(payload.get("reply") or "").strip()
        remaining = MAX_TOOL_ITERATIONS - len(traces)
        if requested and remaining > 0:
            tool_results = []
            for call in requested[:remaining]:
                result = _run_tool(tools, traces, call["tool"], call["args"])
                tool_results.append({"tool": call["tool"], "args": call["args"], "result": result})
            leftover = MAX_TOOL_ITERATIONS - len(traces)
            messages.append({"role": "assistant", "content": json.dumps(payload, ensure_ascii=False)})
            messages.append(
                {
                    "role": "user",
                    "content": (
                        "Tool results:\n"
                        + json.dumps(tool_results, ensure_ascii=False, default=str)
                        + f"\n\nRemaining tool calls: {leftover}. "
                        "If you have enough live numbers, reply now with a markdown comparison table and proposals. "
                        "Otherwise request only the remaining tools you still need, such as get_pair_stats."
                    ),
                }
            )
            continue
        if text_reply:
            reply = text_reply
            proposals = _coerce_proposals(payload, context)
            break
        if requested:
            break
        reply = json.dumps(payload, ensure_ascii=False)
        break

    if not reply:
        messages.append(
            {
                "role": "user",
                "content": (
                    "Tool budget is exhausted. Return JSON only with reply and proposals. "
                    "Do not request more tools. If you screened peers, include a markdown comparison table "
                    "and justify the Primary versus Hedge legs from the tool results already returned."
                ),
            }
        )
        payload = _live_complete(messages)
        reply = str(payload.get("reply") or "").strip()
        proposals = _coerce_proposals(payload, context)
        if not reply:
            reply = "Tool loop reached the eight-step cap. Ask a narrower follow-up if you need another pass."

    if _wants_screen(cleaned) and not any(item.kind == "create_thesis" for item in proposals):
        messages.append({"role": "assistant", "content": json.dumps({"reply": reply}, ensure_ascii=False)})
        extra = (
            "Attach typed proposals for the pair you just recommended. Return JSON only: "
            '{"proposals":[...]} . Include create_thesis with title, market, core_thesis, contrarian_view, '
            "stance relative_value, Long/Short positions, thesis_chart formula PRIMARY/HEDGE, and typed observables."
        )
        if request.context_type == "thesis" and request.context_id and not context.get("locked"):
            extra += " Also include update_thesis for the active thesis slug."
        messages.append({"role": "user", "content": extra})
        payload = _live_complete(messages)
        drafted = _coerce_proposals(payload, context)
        if drafted:
            proposals = drafted
        if not any(item.kind == "create_thesis" for item in proposals):
            match = _PAIR_RE.search(reply)
            if match:
                primary, hedge = match.group(1).upper(), match.group(2).upper()
                proposals = [
                    CopilotProposal(
                        id="create-screened-pair",
                        kind="create_thesis",
                        title="Create thesis",
                        summary=f"Open a watching Long/Short thesis: long {primary} / short {hedge}.",
                        create_thesis=_create_draft(primary, hedge, reply[:800]),
                    ),
                    *proposals,
                ]
                if request.context_type == "thesis" and request.context_id and not context.get("locked"):
                    proposals.append(
                        CopilotProposal(
                            id="update-active-thesis",
                            kind="update_thesis",
                            title="Update thesis",
                            summary=f"Add short {hedge} as a hedge leg and a {primary}/{hedge} driver formula.",
                            update_thesis=_update_draft(request.context_id, primary, hedge),
                        )
                    )

    wants_update = any(
        token in f"{cleaned} {reply}".lower()
        for token in ("update_thesis", "observable", "watchtower", "patch", "add a hedge")
    )
    if (
        request.context_type == "thesis"
        and request.context_id
        and not context.get("locked")
        and wants_update
        and not any(item.kind == "update_thesis" for item in proposals)
    ):
        messages.append({"role": "assistant", "content": json.dumps({"reply": reply}, ensure_ascii=False)})
        messages.append(
            {
                "role": "user",
                "content": (
                    "Attach an update_thesis proposal for the active thesis. Return JSON only: "
                    '{"proposals":[{"id":"update-1","kind":"update_thesis","title":"Update thesis",'
                    '"summary":"...","update_thesis":{"slug":"'
                    + request.context_id
                    + '","add_observables":[{"id":"obs-1","kind":"confirmation","description":"...",'
                    '"rule_type":"qualitative"}]}}]}'
                ),
            }
        )
        payload = _live_complete(messages)
        drafted = _coerce_proposals(payload, context)
        if drafted:
            proposals = [*proposals, *drafted]
        if not any(item.kind == "update_thesis" for item in proposals):
            proposals.append(
                CopilotProposal(
                    id="update-active-thesis",
                    kind="update_thesis",
                    title="Update thesis",
                    summary="Add the proposed Watchtower observable to the active thesis.",
                    update_thesis=CopilotUpdateThesisDraft(
                        slug=request.context_id,
                        add_observables=[
                            Observable(
                                id=f"{request.context_id}-copilot-update",
                                kind="confirmation",
                                description=cleaned[:180],
                                rule_type="qualitative",
                            )
                        ],
                    ),
                )
            )

    if not reply:
        raise LLMError("Live Copilot returned no reply")
    return CopilotChatResponse(
        reply=reply,
        tool_trace=traces,
        proposals=proposals,
        mode="live",
        model=settings.model,
    )


def _normalize_observables(slug: str, items: list[Observable]) -> list[Observable]:
    normalized: list[Observable] = []
    for index, item in enumerate(items):
        description = item.description.strip()
        if not description:
            continue
        observable_id = item.id.strip() or f"{slug}-copilot-{index + 1}"
        normalized.append(
            item.model_copy(
                update={"id": observable_id, "description": description, "status": "holding", "evidence": ""}
            )
        )
    return normalized


def apply_copilot_proposal(proposal: CopilotProposal) -> Thesis:
    now = _now()
    if proposal.kind == "create_thesis":
        draft = proposal.create_thesis
        if draft is None:
            raise ValueError("create_thesis proposal is missing its draft")
        title = draft.title.strip()
        core = draft.core_thesis.strip()
        if not title or not core:
            raise ValueError("Title and core thesis are required")
        slug = _unique_slug(_slugify(title))
        market = (draft.market or draft.category or "General").strip() or "General"
        positions = [
            position.model_copy(update={"ticker": position.ticker.strip().upper(), "size_pct": 0.0})
            for position in draft.positions
            if position.ticker.strip()
        ]
        thesis = Thesis(
            slug=slug,
            title=title,
            market=market,
            theme_tags=draft.theme_tags or ["copilot"],
            status="watching",
            visibility="private",
            stance=draft.stance,
            timeframe=draft.timeframe.strip() or "6-12 months",
            core_thesis=core,
            contrarian_view=draft.contrarian_view.strip()
            or "The catalyst may slip, or the market may already discount the base case.",
            positions=positions,
            observables=_normalize_observables(slug, draft.observables),
            sources=[],
            thesis_chart=draft.thesis_chart,
            expression_strategy=draft.expression_strategy,
            created_at=now,
            updated_at=now,
        )
        ensure_thesis_workspace(slug)
        save_thesis(thesis)
        append_changelog(
            slug,
            ChangelogEntry(
                ts=now,
                actor="chat",
                action="copilot_created_thesis",
                summary=f"CIO approved Copilot draft {slug}.",
            ),
        )
        return thesis

    if proposal.kind == "update_thesis":
        draft = proposal.update_thesis
        if draft is None:
            raise ValueError("update_thesis proposal is missing its patch")
        slug = draft.slug.strip()
        if not slug:
            raise ValueError("update_thesis requires a thesis slug")
        thesis = load_thesis(slug)
        if thesis.locked:
            raise PermissionError(f"Thesis {slug} is locked")
        updates: dict[str, Any] = {"updated_at": now}
        if draft.title:
            updates["title"] = draft.title.strip()
        if draft.core_thesis:
            updates["core_thesis"] = draft.core_thesis.strip()
        if draft.contrarian_view:
            updates["contrarian_view"] = draft.contrarian_view.strip()
        if draft.theme_tags is not None:
            updates["theme_tags"] = draft.theme_tags
        if draft.thesis_chart is not None:
            updates["thesis_chart"] = draft.thesis_chart
        positions = list(thesis.positions)
        if draft.positions is not None:
            positions = [
                position.model_copy(update={"ticker": position.ticker.strip().upper()})
                for position in draft.positions
                if position.ticker.strip()
            ]
        existing = {item.ticker.upper() for item in positions}
        for incoming in draft.add_positions:
            ticker = incoming.ticker.strip().upper()
            if not ticker:
                continue
            if ticker in existing:
                positions = [
                    incoming.model_copy(update={"ticker": ticker, "size_pct": current.size_pct})
                    if current.ticker.upper() == ticker
                    else current
                    for current in positions
                ]
            else:
                positions.append(incoming.model_copy(update={"ticker": ticker, "size_pct": 0.0}))
                existing.add(ticker)
        updates["positions"] = positions
        observables = list(draft.observables) if draft.observables is not None else list(thesis.observables)
        seen = {item.id for item in observables}
        for item in _normalize_observables(slug, draft.add_observables):
            if item.id in seen:
                continue
            observables.append(item)
            seen.add(item.id)
        updates["observables"] = observables
        updated = thesis.model_copy(update=updates)
        save_thesis(updated)
        append_changelog(
            slug,
            ChangelogEntry(
                ts=now,
                actor="chat",
                action="copilot_updated_thesis",
                summary=proposal.summary or f"CIO approved Copilot update on {slug}.",
            ),
        )
        return updated

    if proposal.kind == "save_research_note":
        draft = proposal.save_research_note
        if draft is None:
            raise ValueError("save_research_note proposal is missing its note")
        slug = draft.slug.strip()
        summary = draft.summary.strip()
        if not slug or not summary:
            raise ValueError("Research note requires a thesis slug and summary")
        thesis = load_thesis(slug)
        source_id = f"copilot-{now.replace(':', '').replace('-', '')[-12:]}"
        tickers = ", ".join(ticker.strip().upper() for ticker in draft.tickers if ticker.strip())
        source = SourceRef(
            id=source_id,
            title=draft.title.strip() or "Copilot research note",
            author="PasseyFi Copilot",
            source_type="research",
            date=now[:10],
            stance="refines",
            summary=(summary if not tickers else f"{summary}\nTickers: {tickers}")[:800],
            url=draft.url.strip(),
        )
        updated = thesis.model_copy(update={"sources": [*thesis.sources, source], "updated_at": now})
        save_thesis(updated)
        save_source_text(slug, f"{source_id}.txt", summary + "\n")
        append_changelog(
            slug,
            ChangelogEntry(
                ts=now,
                actor="chat",
                action="copilot_saved_note",
                summary=summary[:240],
            ),
        )
        return updated

    raise ValueError(f"Unknown proposal kind {proposal.kind}")
