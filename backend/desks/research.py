"""Research Desk: turn a crude candidate into a cited IC memo.

Uses ToolRegistry for live facts. Never mutates portfolio sizing.
"""

from __future__ import annotations

import html
import json
import re
from datetime import datetime, timezone

from backend.llm import LLMError, complete_json, is_demo_mode
from backend.models import (
    Catalyst,
    ExpressionStrategy,
    IcExpressionDraft,
    IcRiskDraft,
    KeyFact,
    Observable,
    Position,
    Thesis,
    ThesisChartSpec,
    ThesisCharts,
)
from backend.tools.market_data import build_thesis_charts, fallback_chart_spec, parse_chart_formula
from backend.tools.registry import get_registry

_LONG_DURATION = {"TLT", "TLH", "TMF", "EDV", "VGLT", "SPTL", "TBT"}
_FRONT_END = {"SHY", "SHV", "BIL", "SGOV", "VGSH", "IEI"}
_BOND_TICKERS = _LONG_DURATION | _FRONT_END | {"IEF", "GOVT", "VGIT"}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _trim_words(text: str, limit: int) -> str:
    words = [part for part in text.split() if part]
    if len(words) <= limit:
        return text.strip()
    return " ".join(words[:limit]).rstrip(".,;:") + "."


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [part.strip() for part in parts if part.strip()]


def _tickers(thesis: Thesis) -> list[str]:
    found: list[str] = []
    for position in thesis.positions:
        ticker = position.ticker.strip().upper()
        if ticker and ticker not in found:
            found.append(ticker)
    for observable in thesis.observables:
        if observable.ticker:
            ticker = observable.ticker.strip().upper()
            if ticker and ticker not in found:
                found.append(ticker)
    return found or ["SPY"]


def _primary_ticker(thesis: Thesis) -> str:
    return _tickers(thesis)[0]


def _is_rates_thesis(thesis: Thesis) -> bool:
    blob = f"{thesis.market} {' '.join(thesis.theme_tags)} {thesis.title}".lower()
    return any(token in blob for token in ("rate", "treasury", "bond", "duration", "curve"))


def _gather_context(thesis: Thesis) -> dict:
    registry = get_registry()
    tickers = _tickers(thesis)
    primary = tickers[0]
    queries = [
        f"{thesis.title} {primary} fundamentals catalysts latest",
        f"{thesis.title} bear case risks competing narrative",
        f"{' '.join(tickers)} valuation peers hedge expression",
        f"{thesis.market} {primary} upcoming earnings catalyst calendar",
    ]
    searches = []
    for query in queries:
        try:
            hits = registry.call_tool("web_search", {"query": query, "max_results": 5})
        except Exception as exc:  # noqa: BLE001 — research continues with partial context
            hits = [{"title": "search unavailable", "url": "", "snippet": str(exc)}]
        searches.append({"query": query, "results": hits})

    snapshots = []
    pair_stats = []
    for ticker in tickers:
        try:
            snapshots.append(registry.call_tool("get_ticker_snapshot", {"ticker": ticker}))
        except Exception as exc:  # noqa: BLE001
            snapshots.append({"ticker": ticker, "error": str(exc)})
        try:
            pair_stats.append(registry.call_tool("get_pair_stats", {"ticker": ticker, "benchmark": "SPY"}))
        except Exception as exc:  # noqa: BLE001
            pair_stats.append({"ticker": ticker, "benchmark": "SPY", "error": str(exc)})

    mcp_notes = []
    for tool in registry.list_tools():
        if tool.get("source") != "mcp":
            continue
        try:
            mcp_notes.append(registry.call_tool(tool["name"], {"query": thesis.title}))
        except Exception as exc:  # noqa: BLE001
            mcp_notes.append({"tool": tool.get("name"), "warning": str(exc)})

    return {
        "tickers": tickers,
        "searches": searches,
        "snapshots": snapshots,
        "pair_stats": pair_stats,
        "mcp": mcp_notes,
        "warnings": registry.warnings,
    }


def _search_hits(context: dict) -> list[dict]:
    hits: list[dict] = []
    for block in context.get("searches") or []:
        for item in block.get("results") or []:
            if isinstance(item, dict):
                hits.append(item)
    return hits


def _search_facts(context: dict) -> list[KeyFact]:
    facts: list[KeyFact] = []
    for item in _search_hits(context):
        title = str(item.get("title") or "").strip()
        snippet = str(item.get("snippet") or "").strip()
        url = str(item.get("url") or "").strip()
        if not snippet and not title:
            continue
        facts.append(KeyFact(claim=_trim_words(snippet or title, 22), source_title=title or "Web source", url=url))
        if len(facts) >= 4:
            return facts
    return facts


def _http_url(url: str) -> str:
    cleaned = url.strip()
    if cleaned.startswith("http://") or cleaned.startswith("https://"):
        return cleaned
    return ""


def _snapshot_url(title: str) -> str:
    upper = title.upper()
    for ticker in re.findall(r"\b[A-Z]{1,5}\b", upper):
        if ticker in {"THE", "AND", "FOR", "USD"}:
            continue
        return f"https://finance.yahoo.com/quote/{ticker}"
    return ""


def _cite_facts(facts: list[KeyFact], context: dict) -> list[KeyFact]:
    hits = [item for item in _search_hits(context) if _http_url(str(item.get("url") or ""))]
    unused = list(hits)
    cited: list[KeyFact] = []
    for fact in facts[:4]:
        url = _http_url(fact.url)
        title = fact.source_title
        if not url:
            match = next(
                (
                    item
                    for item in unused
                    if title.lower() in str(item.get("title") or "").lower()
                    or str(item.get("title") or "").lower() in title.lower()
                ),
                None,
            )
            if match is not None:
                url = _http_url(str(match.get("url") or ""))
                unused = [item for item in unused if item is not match]
            elif unused and "snapshot" not in title.lower() and "pair stats" not in title.lower():
                match = unused.pop(0)
                url = _http_url(str(match.get("url") or ""))
        if not url:
            url = _snapshot_url(title)
        cited.append(
            fact.model_copy(
                update={
                    "url": url,
                    "source_title": title,
                    "claim": _trim_words(fact.claim, 22),
                }
            )
        )
    return cited[:4]


def _snapshot_map(context: dict) -> dict[str, dict]:
    mapped: dict[str, dict] = {}
    for item in context.get("snapshots") or []:
        ticker = str(item.get("ticker") or "").upper()
        if ticker:
            mapped[ticker] = item
    return mapped


def _demo_expression(thesis: Thesis, context: dict) -> dict:
    tickers = _tickers(thesis)
    primary = tickers[0]
    snapshots = _snapshot_map(context)
    facts = _search_facts(context)
    if len(facts) < 3:
        facts.extend(
            [
                KeyFact(
                    claim=_trim_words(thesis.core_thesis, 22),
                    source_title=thesis.sources[0].title if thesis.sources else "Candidate memo",
                    url="",
                ),
                KeyFact(
                    claim=f"{primary} is the liquid expression of this thesis.",
                    source_title="ThesisOS demo research",
                    url="",
                ),
                KeyFact(
                    claim=_trim_words(thesis.contrarian_view, 22),
                    source_title="Candidate bear case",
                    url="",
                ),
            ]
        )
    facts = facts[:4]
    earnings = snapshots.get(primary, {}).get("next_earnings_date") or "Next window"
    positions = []
    for ticker in tickers[:2]:
        positions.append(
            Position(
                ticker=ticker,
                direction="long" if thesis.stance != "bear" else "short",
                size_pct=next((p.size_pct for p in thesis.positions if p.ticker.upper() == ticker), 0.0),
                role="primary expression",
                entry_price=snapshots.get(ticker, {}).get("price"),
                invalidation_price=None,
                leg_type="primary",
                rationale=f"{ticker} is the liquid expression.",
            ).model_dump()
        )
    core = _trim_words(
        f"{thesis.core_thesis.split('.')[0].strip()}. The variant view is that the market has not priced the mechanism.",
        55,
    )
    return {
        "core_thesis": core,
        "key_facts": [fact.model_dump() for fact in facts],
        "expression_strategy": ExpressionStrategy(
            structure="directional",
            rationale=f"Express {thesis.title} directly through {', '.join(tickers[:2])}.",
            hedge_rationale="",
        ).model_dump(),
        "positions": positions,
        "catalysts": [
            Catalyst(
                date_or_window=str(earnings),
                event=f"{primary} update on the thesis mechanism",
                expected_impact="Confirms or challenges the operating path.",
            ).model_dump(),
            Catalyst(
                date_or_window="Next quarter",
                event=f"{thesis.market} data print",
                expected_impact="Shows whether the mechanism is still intact.",
            ).model_dump(),
        ],
        "stance": thesis.stance,
        "thesis_chart": fallback_chart_spec(thesis).model_dump(),
    }


def _demo_risk(thesis: Thesis, context: dict) -> dict:
    primary = _primary_ticker(thesis)
    observables = [
        Observable(
            id=f"{thesis.slug}-conf-1",
            kind="confirmation",
            description="Follow-on evidence continues to confirm the original mechanism.",
            rule_type="qualitative",
            data_source="company filings and trade press",
        ).model_dump(),
        Observable(
            id=f"{thesis.slug}-inv-1",
            kind="invalidation",
            description="Primary-source evidence falsifies the original mechanism.",
            rule_type="qualitative",
            data_source="company guidance and specialist sources",
        ).model_dump(),
        Observable(
            id=f"{thesis.slug}-inv-2",
            kind="invalidation",
            description="Policy or demand regime shifts against the thesis.",
            rule_type="qualitative",
            data_source="regulator releases and macro data",
        ).model_dump(),
    ]
    if _is_rates_thesis(thesis):
        observables.append(
            Observable(
                id=f"{thesis.slug}-inv-yield",
                kind="invalidation",
                description="US10Y holds above 5.25 for 5 sessions as hike pricing returns.",
                rule_type="price_rule",
                ticker="US10Y",
                operator="gt",
                threshold=5.25,
                days=5,
                data_source="yfinance macro alias US10Y/^TNX",
            ).model_dump()
        )
    return {
        "pre_mortem": f"The {primary} mechanism fails if the regime flips.",
        "contrarian_view": (
            "Fundamental: the original mechanism can stall.\n"
            "Positioning: the trade is already crowded.\n"
            "Macro: a policy reversal can overwhelm the setup."
        ),
        "observables": observables,
    }


def _looks_like_invalidation(description: str) -> bool:
    lowered = description.lower()
    return any(
        token in lowered
        for token in ("invalidat", "falsif", "kill", "exit", "stop out", "breaks the thesis", "thesis is wrong")
    )


def _near(value: float | None, reference: float | None, pct: float) -> bool:
    if value is None or reference is None or reference == 0:
        return False
    return abs(value - reference) / abs(reference) <= pct


def _discipline_expression(thesis: Thesis, draft: IcExpressionDraft) -> IcExpressionDraft:
    positions: list[Position] = []
    primaries = {item.ticker.strip().upper() for item in draft.positions if item.leg_type != "hedge"}
    if not primaries:
        primaries = {item.ticker.strip().upper() for item in thesis.positions}
    rates = _is_rates_thesis(thesis)
    kept_hedge = False
    for position in draft.positions:
        ticker = position.ticker.strip().upper()
        rationale = _trim_words(position.rationale or position.role, 15)
        if position.leg_type == "hedge" or position.direction == "short" and ticker in _FRONT_END:
            mismatch = bool(primaries & _LONG_DURATION) and ticker in _FRONT_END
            token_rates_hedge = rates and ticker in (_FRONT_END | {"SPY"})
            dv01_ok = "dv01" in (draft.expression_strategy.hedge_rationale or "").lower()
            if mismatch or (token_rates_hedge and not dv01_ok):
                continue
            kept_hedge = True
        invalidation_price = position.invalidation_price
        if ticker in _BOND_TICKERS:
            invalidation_price = None
        positions.append(
            position.model_copy(
                update={"ticker": ticker, "rationale": rationale, "invalidation_price": invalidation_price}
            )
        )
    if not positions:
        positions = [
            item.model_copy(
                update={
                    "rationale": _trim_words(item.rationale or item.role, 15),
                    "invalidation_price": None if item.ticker.strip().upper() in _BOND_TICKERS else item.invalidation_price,
                }
            )
            for item in thesis.positions
            if item.leg_type != "hedge"
        ]
    structure = draft.expression_strategy.structure
    hedge_rationale = draft.expression_strategy.hedge_rationale
    if not kept_hedge:
        structure = "directional"
        hedge_rationale = ""
        positions = [item.model_copy(update={"leg_type": "primary"}) for item in positions]
    facts = [
        fact.model_copy(update={"claim": _trim_words(fact.claim, 22)})
        for fact in draft.key_facts[:4]
    ]
    catalysts = []
    for item in draft.catalysts[:3]:
        catalysts.append(
            item.model_copy(
                update={
                    "event": _trim_words(item.event, 16),
                    "expected_impact": _trim_words(item.expected_impact, 16),
                }
            )
        )
    core = _trim_words(" ".join(_sentences(draft.core_thesis)[:2]) or draft.core_thesis, 55)
    return draft.model_copy(
        update={
            "core_thesis": core,
            "key_facts": facts,
            "expression_strategy": draft.expression_strategy.model_copy(
                update={
                    "structure": structure,
                    "rationale": _trim_words(draft.expression_strategy.rationale, 40),
                    "hedge_rationale": _trim_words(hedge_rationale, 30) if hedge_rationale else "",
                }
            ),
            "positions": positions,
            "catalysts": catalysts,
            "thesis_chart": _discipline_chart_spec(thesis, draft.thesis_chart),
        }
    )


def _discipline_chart_spec(thesis: Thesis, spec: ThesisChartSpec | None) -> ThesisChartSpec:
    if spec and parse_chart_formula(spec.formula)[1]:
        title = spec.title.strip() or spec.formula.strip()
        return spec.model_copy(
            update={
                "title": _trim_words(title, 12),
                "formula": spec.formula.strip(),
                "note": _trim_words(spec.note, 22) if spec.note else "",
            }
        )
    return fallback_chart_spec(thesis)


def _bear_bullets(text: str) -> str:
    raw = [line.strip(" -•\t") for line in text.splitlines() if line.strip()]
    if len(raw) < 3:
        raw = _sentences(text)
    bullets = [_trim_words(item, 22) for item in raw[:3]]
    while len(bullets) < 3:
        bullets.append("The strongest counter-argument is a regime shift against the mechanism.")
    return "\n".join(bullets)


def _discipline_risk(thesis: Thesis, draft: IcRiskDraft, context: dict) -> IcRiskDraft:
    snapshots = _snapshot_map(context)
    cleaned: list[Observable] = []
    for index, item in enumerate(draft.observables, start=1):
        kind = item.kind
        if kind == "confirmation" and _looks_like_invalidation(item.description):
            kind = "invalidation"
        ticker = (item.ticker or "").upper() or None
        rule_type = item.rule_type
        snapshot = snapshots.get(ticker or "", {})
        price = snapshot.get("price")
        if rule_type == "price_rule":
            if item.operator is None or item.threshold is None or not ticker:
                rule_type = "qualitative"
            elif kind == "entry" and _near(item.threshold, price if isinstance(price, (int, float)) else None, 0.02):
                continue
            elif kind == "invalidation" and ticker in _BOND_TICKERS and item.operator == "lt":
                continue
        cleaned.append(
            item.model_copy(
                update={
                    "id": item.id or f"{thesis.slug}-ic-{index}",
                    "kind": kind,
                    "description": _trim_words(item.description, 20),
                    "rule_type": rule_type,
                    "ticker": ticker,
                    "data_source": item.data_source or ("yfinance" if rule_type == "price_rule" else "desk sources"),
                    "status": "holding",
                }
            )
        )

    entries = [item for item in cleaned if item.kind == "entry"][:1]
    confirmations = [item for item in cleaned if item.kind == "confirmation"][:2]
    invalidations = [item for item in cleaned if item.kind == "invalidation"][:3]
    if not confirmations:
        confirmations = [
            Observable(
                id=f"{thesis.slug}-conf-fallback",
                kind="confirmation",
                description="Follow-on evidence continues to confirm the IC mechanism.",
                rule_type="qualitative",
                data_source="ingested sources and trade press",
            )
        ]
    while len(invalidations) < 2:
        invalidations.append(
            Observable(
                id=f"{thesis.slug}-inv-qual-{len(invalidations) + 1}",
                kind="invalidation",
                description="A regime shift falsifies the original mechanism.",
                rule_type="qualitative",
                data_source="policy releases and primary sources",
            )
        )
    pre_mortem = _trim_words(" ".join(_sentences(draft.pre_mortem)[:1]), 22) if draft.pre_mortem.strip() else ""
    bear = _bear_bullets(draft.contrarian_view or thesis.contrarian_view)
    if pre_mortem and pre_mortem.lower() in bear.lower():
        pre_mortem = ""
    return draft.model_copy(
        update={
            "pre_mortem": pre_mortem,
            "contrarian_view": bear,
            "observables": entries + confirmations + invalidations,
        }
    )


def _preserve_sizes(original: Thesis, positions: list[Position]) -> list[Position]:
    sizes = {item.ticker.upper(): item.size_pct for item in original.positions}
    preserved: list[Position] = []
    for position in positions:
        ticker = position.ticker.strip().upper()
        preserved.append(position.model_copy(update={"ticker": ticker, "size_pct": sizes.get(ticker, 0.0)}))
    return preserved


def build_ic_case(thesis: Thesis) -> Thesis:
    """Gather live context, construct the IC memo, and persist via the caller."""
    context = _gather_context(thesis)
    context_json = json.dumps(context, default=str)

    expression_result = complete_json(
        purpose="research.build_ic_case.expression",
        system_prompt=(
            "You are the Research Desk building a concise hedge-fund IC case. Return JSON matching "
            "IcExpressionDraft. Hard limits: core_thesis is at most 2 sentences and 55 words; "
            "key_facts is 3-4 objects, never plain strings, each with claim (at most 22 words and live numbers), "
            "source_title, and url; catalysts is at most 3 objects with date_or_window, event, and expected_impact; "
            "positions is an array of objects with ticker, direction, role, and rationale; "
            "expression_strategy is an object with structure, rationale, and hedge_rationale; "
            "Position.rationale is at most 15 words. "
            "Default expression_strategy.structure to directional. Use long_short_pair or basket only when "
            "a hedge leg genuinely neutralizes a specific unintended risk, such as equity beta on a single-stock "
            "short or a DV01-matched curve trade. Never add a low-duration token hedge such as short SHY against "
            "long TLT. Do not invent portfolio sizes. "
            "thesis_chart is one supporting chart for the core idea, not a restatement of the trade legs. "
            "Return an object with title, formula, and note. formula must be yfinance-fetchable: a single ticker "
            "or macro alias (US10Y, US2Y, DXY, WTI, VIX), a comma-separated overlay of up to 4 tickers, or A/B "
            "for a ratio such as VRT/SMH. Prefer the factor that would confirm or refute the mechanism. "
            "Do not invent unpublished series such as Fed dots, surveys, or fund flows; if the idea is rates, "
            "use US10Y or US2Y. note is at most 22 words on why the chart supports the thesis."
        ),
        user_prompt=f"Thesis JSON:\n{thesis.model_dump_json()}\n\nLive context:\n{context_json}",
        response_model=IcExpressionDraft,
        mock_override=_demo_expression(thesis, context),
    )
    expression = expression_result.data
    if not isinstance(expression, IcExpressionDraft):
        expression = IcExpressionDraft.model_validate(expression)
    expression = _discipline_expression(thesis, expression)

    risk_result = complete_json(
        purpose="research.build_ic_case.risk",
        system_prompt=(
            "You are the Research Desk writing a concise bear case and observables. Return JSON matching "
            "IcRiskDraft. contrarian_view must be exactly 3 short bullets covering fundamental, positioning, "
            "and macro counters, each at most 22 words, separated by newlines. pre_mortem must be empty or one "
            "sentence and must not repeat the bear case. Observables: 0-1 entry, 1-2 confirmation, 2-3 invalidation, "
            "each at most 20 words. price_rule is optional and only allowed when a yield, spread, or relative level "
            "genuinely falsifies the mechanism. Never use a 52-week-low stop on a bond or value trade. Never set an "
            "entry trigger within 2% of the current price. Prefer regime invalidations such as hawkish Fed repricing "
            "or sustained bear steepening."
        ),
        user_prompt=(
            f"Thesis JSON:\n{thesis.model_dump_json()}\n\nExpression draft:\n{expression.model_dump_json()}\n\n"
            f"Live context:\n{context_json}"
        ),
        response_model=IcRiskDraft,
        mock_override=_demo_risk(thesis, context),
    )
    risk = risk_result.data
    if not isinstance(risk, IcRiskDraft):
        risk = IcRiskDraft.model_validate(risk)
    risk = _discipline_risk(thesis, risk, context)

    if not is_demo_mode() and (not expression.key_facts or not risk.observables):
        raise LLMError("Live IC case build returned an incomplete memo")

    positions = _preserve_sizes(thesis, expression.positions or thesis.positions)
    next_status = "watching" if thesis.status == "candidate" else thesis.status
    return thesis.model_copy(
        update={
            "core_thesis": expression.core_thesis or thesis.core_thesis,
            "contrarian_view": risk.contrarian_view or thesis.contrarian_view,
            "stance": expression.stance,
            "positions": positions,
            "observables": risk.observables,
            "key_facts": _cite_facts(expression.key_facts, context),
            "expression_strategy": expression.expression_strategy,
            "thesis_chart": expression.thesis_chart,
            "catalysts": expression.catalysts,
            "pre_mortem": risk.pre_mortem,
            "ic_case_built": True,
            "status": next_status,
            "updated_at": _now(),
        }
    )


def _chart_slot(chart_id: str) -> str:
    safe_id = html.escape(chart_id)
    return (
        f"<div class='chart-panel' id='{safe_id}'></div>"
        f"<div class='chart-legend' id='{safe_id}-legend'></div>"
    )


def _gauge_fields(gauge: object) -> tuple[float | None, float | None, float | None]:
    if gauge is None:
        return None, None, None
    return getattr(gauge, "low_52w", None), getattr(gauge, "high_52w", None), getattr(gauge, "price", None)


def _range_bar(low: float | None, high: float | None, price: float | None) -> str:
    if low is None or high is None or price is None or high <= low:
        return "<span class='meta'>—</span>"
    pct = max(0.0, min(100.0, ((price - low) / (high - low)) * 100.0))
    return (
        "<div class='range-track'>"
        f"<span class='range-mark' style='left:{pct:.1f}%'></span>"
        "</div>"
        f"<div class='meta mono'>{low:.2f} — {price:.2f} — {high:.2f}</div>"
    )


def render_dossier_html(
    thesis: Thesis,
    charts: ThesisCharts | None = None,
    changelog: list | None = None,
    thesis_vol_pct: float | None = None,
) -> str:
    """Return a self-contained HTML IC dossier."""

    def esc(value: object) -> str:
        return html.escape("" if value is None else str(value))

    if charts is not None:
        brief = charts
    else:
        try:
            brief = build_thesis_charts(thesis)
        except Exception:  # noqa: BLE001 — dossier still renders without live charts
            brief = ThesisCharts()
    facts = "".join(
        (
            "<li><p>"
            + esc(fact.claim)
            + "</p><p class='meta'>"
            + (
                f"<a href='{esc(fact.url)}'>{esc(fact.source_title)}</a>"
                if fact.url
                else esc(fact.source_title)
            )
            + "</p></li>"
        )
        for fact in thesis.key_facts
    ) or "<li>No cited key facts yet.</li>"

    strategy = thesis.expression_strategy
    strategy_html = (
        f"<p><strong>{esc(strategy.structure.replace('_', ' '))}</strong></p>"
        f"<p>{esc(strategy.rationale)}</p>"
        + (f"<p>{esc(strategy.hedge_rationale)}</p>" if strategy.hedge_rationale else "")
        if strategy
        else "<p>No expression strategy locked.</p>"
    )

    range_map = {item.ticker: item for item in brief.ranges}
    positions = "".join(
        (
            "<tr>"
            f"<td class='mono'>{esc(position.ticker)}</td>"
            f"<td>{esc(position.leg_type)}</td>"
            f"<td>{esc(position.direction)}</td>"
            f"<td>{esc(position.rationale or position.role)}</td>"
            f"<td>{_range_bar(*_gauge_fields(range_map.get(position.ticker)))}</td>"
            f"<td class='mono'>{position.size_pct:.1f}%</td>"
            "</tr>"
        )
        for position in thesis.positions
    )

    catalysts = "".join(
        (
            "<li><span class='mono'>"
            + esc(item.date_or_window)
            + "</span> — "
            + esc(item.event)
            + "</li>"
        )
        for item in thesis.catalysts
    ) or "<li>No catalyst calendar yet.</li>"

    bear_items = "".join(f"<li>{esc(line)}</li>" for line in thesis.contrarian_view.splitlines() if line.strip())
    grouped = {"entry": [], "confirmation": [], "invalidation": []}
    for observable in thesis.observables:
        grouped.setdefault(observable.kind, []).append(observable)

    observable_html = []
    for kind in ("entry", "confirmation", "invalidation"):
        rows = grouped.get(kind) or []
        items = "".join(
            (
                "<li><p>"
                + esc(item.description)
                + "</p><p class='meta'>"
                + esc(item.status)
                + " · "
                + esc(item.rule_type)
                + (" · " + esc(item.data_source) if item.data_source else "")
                + (
                    f" · {esc(item.ticker)} {esc(item.operator)} {esc(item.threshold)}"
                    if item.rule_type == "price_rule"
                    else ""
                )
                + (f" · {esc(item.evidence)}" if item.evidence else "")
                + "</p></li>"
            )
            for item in rows
        ) or "<li>None locked.</li>"
        observable_html.append(f"<h3>{kind.title()}</h3><ul>{items}</ul>")

    context_html = "<p class='meta'>No supporting chart for this thesis.</p>"
    if brief.context:
        context_html = (
            f"<h3>{esc(brief.context.title)}</h3>"
            + _chart_slot("chart-context")
            + (f"<p class='meta'>{esc(brief.context.note)}</p>" if brief.context.note else "")
        )

    tickers = ", ".join(position.ticker for position in thesis.positions) or "—"
    vol_label = f"{thesis_vol_pct:.2f}%" if thesis_vol_pct is not None else "—"
    last_checked = max((item.last_checked for item in thesis.observables if item.last_checked), default=thesis.updated_at)
    forked = (
        f"<p class='meta'>Forked from <span class='mono'>{esc(thesis.forked_from)}</span></p>"
        if thesis.forked_from
        else ""
    )
    charts_json = json.dumps(brief.model_dump(mode="json"), ensure_ascii=True).replace("<", "\\u003c")
    log_items = "".join(
        (
            "<li><p class='meta'><span class='mono'>"
            + esc(getattr(entry, "ts", ""))
            + "</span> · "
            + esc(getattr(entry, "actor", ""))
            + " · "
            + esc(getattr(entry, "action", ""))
            + "</p><p>"
            + esc(getattr(entry, "summary", ""))
            + "</p></li>"
        )
        for entry in (changelog or [])
    ) or "<li>No decision log entries yet.</li>"

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{esc(thesis.title)} — Public Dossier</title>
  <script>
    try {{
      if (localStorage.getItem("thesisos-theme") === "dark") {{
        document.documentElement.classList.add("dark");
      }}
    }} catch (err) {{}}
  </script>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Geist:wght@400;500;600;700&family=Geist+Mono:wght@400;500&display=swap" rel="stylesheet" />
  <style>
    :root {{
      --paper: #fafafa;
      --surface: #ffffff;
      --hover: #f4f4f5;
      --ink: #0a0a0a;
      --muted: #737373;
      --line: #e5e5e5;
      --forest: #15803d;
      --amber: #b45309;
      --crimson: #dc2626;
    }}
    html.dark {{
      --paper: #171717;
      --surface: #0a0a0a;
      --hover: #262626;
      --ink: #fafafa;
      --muted: #a3a3a3;
      --line: #2a2a2a;
      --forest: #4ade80;
      --amber: #fbbf24;
      --crimson: #f87171;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--paper);
      color: var(--ink);
      font-family: "Geist", "Plus Jakarta Sans", Inter, sans-serif;
      font-feature-settings: "ss01" on, "cv11" on;
    }}
    .shell {{
      max-width: 64rem;
      margin: 8px auto;
      min-height: calc(100vh - 16px);
      overflow: hidden;
      border-radius: 12px;
      background: var(--surface);
      box-shadow: 0 1px 2px rgb(0 0 0 / 0.04);
    }}
    header {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      border-bottom: 1px solid var(--line);
      padding: 12px 32px;
    }}
    .theme-toggle {{
      border: 0;
      border-radius: 6px;
      background: transparent;
      color: var(--muted);
      padding: 6px;
      cursor: pointer;
    }}
    .theme-toggle:hover {{ background: var(--hover); color: var(--ink); }}
    main {{ margin: 0 auto; padding: 32px 32px 64px; }}
    h1, h2, h3 {{ font-family: inherit; font-weight: 600; letter-spacing: -0.02em; }}
    h1 {{ font-size: 24px; margin: 4px 0 8px; }}
    h2 {{ font-size: 24px; margin: 0 0 8px; }}
    h3 {{ font-size: 11px; letter-spacing: 0.12em; text-transform: uppercase; color: var(--muted); font-weight: 500; }}
    p {{ line-height: 1.6; }}
    .meta {{ color: var(--muted); font-size: 13px; }}
    .kicker {{ color: var(--muted); font-size: 12px; letter-spacing: 0.16em; text-transform: uppercase; }}
    .mono {{ font-family: "Geist Mono", "JetBrains Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; }}
    .metrics {{
      display: grid;
      gap: 12px;
      margin-top: 16px;
      border: 1px solid var(--line);
      border-radius: 12px;
      background: var(--surface);
      padding: 16px;
    }}
    @media (min-width: 640px) {{ .metrics {{ grid-template-columns: repeat(3, minmax(0, 1fr)); }} }}
    section {{
      background: var(--surface);
      border: 1px solid var(--line);
      border-radius: 12px;
      padding: 20px;
      margin-top: 16px;
    }}
    .thesis-row {{
      display: grid;
      gap: 16px;
      margin-top: 16px;
    }}
    .thesis-row section {{ margin-top: 0; }}
    @media (min-width: 768px) {{
      .thesis-row {{ grid-template-columns: 1fr 1fr; }}
    }}
    .legs-chart {{
      margin-top: 16px;
    }}
    .chart-panel {{
      min-height: 300px;
      height: 300px;
      width: 100%;
      border: 1px solid var(--line);
      background: var(--paper);
      padding: 8px;
    }}
    .chart-legend {{
      display: flex;
      flex-wrap: wrap;
      gap: 12px;
      margin-top: 8px;
    }}
    .chart-legend-item {{
      margin: 0;
      color: var(--muted);
      font-size: 11px;
    }}
    table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
    th, td {{ border-top: 1px solid var(--line); text-align: left; padding: 8px; vertical-align: top; }}
    th {{ color: var(--muted); font-size: 11px; letter-spacing: 0.12em; text-transform: uppercase; font-weight: 500; }}
    a {{ color: var(--ink); }}
    ul {{ padding-left: 18px; }}
    li {{ margin: 8px 0; }}
    .range-track {{ position: relative; height: 6px; width: 120px; background: var(--line); border-radius: 999px; }}
    .range-mark {{ position: absolute; top: -3px; width: 2px; height: 12px; background: var(--ink); }}
  </style>
</head>
<body>
  <div class="shell">
  <header>
    <p class="kicker">ThesisOS · Public Dossier</p>
    <button class="theme-toggle" id="theme-toggle" type="button" aria-label="Switch to dark theme" title="Dark theme">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
      </svg>
    </button>
  </header>
  <main>
    <p class="kicker">{esc(thesis.market)}</p>
    <h1>{esc(thesis.title)}</h1>
    <p class="meta">{esc(thesis.stance)} · {esc(thesis.timeframe)}</p>
    {forked}
    <div class="metrics">
      <p class="meta">Tickers<br /><span class="mono">{esc(tickers)}</span></p>
      <p class="meta">Thesis vol<br /><span class="mono">{esc(vol_label)}</span></p>
      <p class="meta">Last checked<br /><span class="mono">{esc(last_checked)}</span></p>
    </div>
    <div class="thesis-row">
      <section>
        <h2>Core thesis</h2>
        <p>{esc(thesis.core_thesis)}</p>
      </section>
      <section>
        {context_html}
      </section>
    </div>
    <section>
      <h2>Expression &amp; hedge</h2>
      {strategy_html}
      <h3>Portfolio expression</h3>
      <table>
        <thead><tr><th>Ticker</th><th>Leg</th><th>Side</th><th>Rationale</th><th>52w range</th><th>Size</th></tr></thead>
        <tbody>{positions}</tbody>
      </table>
      <div class="legs-chart">
        <h3>Legs, rebased to 100</h3>
        {_chart_slot("chart-legs")}
      </div>
    </section>
    <section>
      <h2>Bear case</h2>
      {f"<p>{esc(thesis.pre_mortem)}</p>" if thesis.pre_mortem else ""}
      <ul>{bear_items or "<li>No bear case written.</li>"}</ul>
    </section>
    <section>
      <h2>Observables</h2>
      {''.join(observable_html)}
    </section>
    <section>
      <h2>Catalyst calendar</h2>
      <ul>{catalysts}</ul>
    </section>
    <section>
      <h2>Key facts</h2>
      <ul>{facts}</ul>
    </section>
    <section>
      <h2>Decision changelog</h2>
      <ul>{log_items}</ul>
    </section>
  </main>
  </div>
  <script>
    (function () {{
      var button = document.getElementById("theme-toggle");
      var moon = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>';
      var sun = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41"></path></svg>';
      function sync() {{
        var dark = document.documentElement.classList.contains("dark");
        button.innerHTML = dark ? sun : moon;
        button.setAttribute("aria-label", dark ? "Switch to light theme" : "Switch to dark theme");
        button.setAttribute("title", dark ? "Light theme" : "Dark theme");
      }}
      button.addEventListener("click", function () {{
        var dark = !document.documentElement.classList.contains("dark");
        document.documentElement.classList.toggle("dark", dark);
        try {{ localStorage.setItem("thesisos-theme", dark ? "dark" : "light"); }} catch (err) {{}}
        sync();
      }});
      sync();
    }})();
  </script>
  <script type="application/json" id="thesis-charts">__THESIS_CHARTS_JSON__</script>
  <script src="/static/dossier-charts.js"></script>
</body>
</html>
""".replace("__THESIS_CHARTS_JSON__", charts_json)
