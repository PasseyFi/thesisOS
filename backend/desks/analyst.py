"""Analyst Desk: extract InboxClaims for CIO triage.

The desk writes pending claims to the inbox. It never matches a claim onto a
running thesis and never mutates a thesis or portfolio until the CIO creates
a new workspace or appends selected fields through an explicit merge.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone

from backend.llm import complete_json
from backend.models import (
    AggregatedClaim,
    AggregationBook,
    AggregationEnvelope,
    AggregationResult,
    ChangelogEntry,
    ClaimsEnvelope,
    ExecutionMeta,
    ClaimTicker,
    InboxClaim,
    IngestResult,
    MergeAppendRequest,
    Observable,
    Position,
    ResearchMemo,
    SourceMeta,
    SourceRef,
    Thesis,
    ThesisDraftRequest,
    coerce_claim_tickers,
    coerce_suggested_observables,
    normalize_theme_tags,
)
from backend.storage import (
    append_changelog,
    ensure_thesis_workspace,
    list_inbox_claims,
    load_aggregation_book,
    load_inbox_claim,
    load_thesis,
    save_aggregation_book,
    save_inbox_claim,
    save_source_text,
    save_thesis,
    slug_taken,
    thesis_workspace_ready,
    StorageError,
)

_TICKER_RE = re.compile(r"\b[A-Z]{1,5}\b")
_STOP_TICKERS = {
    "A",
    "I",
    "AI",
    "US",
    "CEO",
    "CPI",
    "ETF",
    "GDP",
    "LLM",
    "THE",
    "AND",
    "FOR",
    "NEW",
    "YOY",
    "QOQ",
    "USD",
    "EPS",
    "FCF",
    "CIO",
    "PM",
    "IC",
}


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _today() -> str:
    return datetime.now(timezone.utc).date().isoformat()


def _claim_id(text: str, meta: SourceMeta, index: int) -> str:
    digest = hashlib.sha1(f"{meta.title}|{meta.date}|{index}|{text[:240]}".encode("utf-8")).hexdigest()
    return f"claim-{digest[:12]}"


def _detect_tickers(text: str) -> list[str]:
    found: list[str] = []
    for match in _TICKER_RE.findall(text):
        if match in _STOP_TICKERS or match in found:
            continue
        found.append(match)
    return found[:8]


def _slugify(title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    slug = slug[:72].strip("-")
    return slug or "candidate-thesis"


def _unique_slug(base: str) -> str:
    """Allocate a globally unique slug so two users can share the same title."""
    stem = (base or "candidate-thesis")[:63].strip("-") or "candidate-thesis"
    for _attempt in range(12):
        slug = f"{stem}-{uuid.uuid4().hex[:8]}"
        if not slug_taken(slug):
            return slug
    raise RuntimeError("Could not allocate a unique thesis slug")


def _infer_theme_tags(market: str, text: str, tickers: list[str]) -> list[str]:
    lowered = text.lower()
    ticker_set = {ticker.upper() for ticker in tickers}
    tags: list[str] = []
    market_tag = normalize_theme_tags(market)
    tags.extend(market_tag)
    rules: list[tuple[bool, str]] = [
        (bool(ticker_set & {"VRT", "ETN", "CEG", "GEV"}) or "hyperscaler" in lowered or "data center" in lowered, "ai-capex"),
        ("interconnect" in lowered or "switchgear" in lowered or bool(ticker_set & {"VRT", "ETN"}), "data-center-infrastructure"),
        ("power" in lowered or "generation" in lowered or "CEG" in ticker_set, "power-generation"),
        ("copper" in lowered or bool(ticker_set & {"FCX", "COPX"}), "copper"),
        ("uranium" in lowered or bool(ticker_set & {"CCJ", "URA"}), "uranium"),
        ("electrification" in lowered or "grid" in lowered, "electrification"),
        ("steepener" in lowered or "treasury" in lowered or bool(ticker_set & {"TBT", "SHY"}), "us-rates"),
        ("bitcoin" in lowered or "btc" in lowered, "crypto"),
        ("gold" in lowered, "gold"),
        ("credit" in lowered or "high-yield" in lowered or "high yield" in lowered, "credit"),
        ("dollar" in lowered or "usd" in lowered, "usd"),
        ("liquidity" in lowered, "liquidity"),
    ]
    for matched, tag in rules:
        if matched:
            tags.append(tag)
    return normalize_theme_tags(tags)


def _infer_market(text: str, tickers: list[str]) -> str:
    lowered = text.lower()
    ticker_set = {ticker.upper() for ticker in tickers}
    if ticker_set & {"VRT", "ETN", "CEG"} or any(
        token in lowered for token in ("interconnect", "switchgear", "hyperscaler", "data center", "data-center")
    ):
        return "AI / Utilities"
    if ticker_set & {"FCX", "COPX"} or any(token in lowered for token in ("copper", "concentrate")):
        return "Commodities"
    if ticker_set & {"TBT", "SHY"} or any(
        token in lowered for token in ("steepener", "term premium", "2s30s", "treasury", "liquidity")
    ):
        return "US Rates"
    if ticker_set & {"CCJ", "URA"} or any(token in lowered for token in ("uranium", "reactor")):
        return "Commodities"
    if any(token in lowered for token in ("bitcoin", "btc", "crypto")):
        return "Digital Assets"
    if any(token in lowered for token in ("gold", "commodity", "commodities")):
        return "Commodities"
    return "General"


def _first_text(*values: object) -> str:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, list):
            joined = " ".join(str(item).strip() for item in value if str(item).strip())
            if joined:
                return joined
    return ""


def _claim_symbols(tickers: list[ClaimTicker] | list[str]) -> list[str]:
    symbols: list[str] = []
    for item in tickers:
        ticker = item.ticker if isinstance(item, ClaimTicker) else str(item)
        symbol = ticker.strip().upper()
        if symbol and symbol not in symbols:
            symbols.append(symbol)
    return symbols


def _stance_from_legs(tickers: list[ClaimTicker]) -> str:
    directions = {item.direction for item in tickers}
    if directions == {"short"}:
        return "bear"
    if directions == {"long", "short"}:
        return "relative_value"
    return "bull"


def _append_unique_text(existing: str, addition: str) -> str:
    extra = addition.strip()
    if not extra:
        return existing
    if extra.lower() in existing.lower():
        return existing
    if not existing.strip():
        return extra
    return f"{existing.rstrip()}\n\n{extra}"


def _string_list(value: object, *, uppercase: bool = False) -> list[str]:
    items: list[str] = []
    if isinstance(value, list):
        items = [str(item).strip() for item in value if str(item).strip()]
    elif isinstance(value, str) and value.strip():
        items = [part.strip() for part in re.split(r"[,;/]", value) if part.strip()]
    if uppercase:
        return [item.upper() for item in items]
    return items


def _observable_payloads(value: object) -> list[dict[str, str]]:
    return coerce_suggested_observables(value)


def coerce_claims_envelope(payload: dict, text: str, meta: SourceMeta) -> dict:
    """Map loosely shaped live LLM JSON onto the canonical ClaimsEnvelope."""
    raw_claims: list[object] | None = None
    for key in ("claims", "extracted_claims", "inbox_claims", "items"):
        value = payload.get(key)
        if isinstance(value, list):
            raw_claims = value
            break
    if raw_claims is None and any(key in payload for key in ("claim", "core_thesis", "title")):
        raw_claims = [payload]
    if raw_claims is None:
        raw_claims = []

    claims: list[dict] = []
    for index, item in enumerate(raw_claims):
        if isinstance(item, str):
            item = {"claim": item}
        if not isinstance(item, dict):
            continue
        core = _first_text(
            item.get("core_thesis"),
            item.get("claim"),
            item.get("thesis"),
            item.get("statement"),
            item.get("summary"),
        )
        title = _first_text(item.get("title"), item.get("headline"), core[:90], meta.title)
        tickers = coerce_claim_tickers(
            item.get("tickers") or item.get("positions") or item.get("symbols") or item.get("assets")
        )
        if not tickers:
            tickers = coerce_claim_tickers(_detect_tickers(core or text))
        symbols = _claim_symbols([ClaimTicker.model_validate(row) for row in tickers])
        observables = _observable_payloads(
            item.get("suggested_observables")
            or item.get("observables")
            or item.get("entry_exit_criteria")
            or item.get("invalidation")
        )
        market = _first_text(item.get("market")) or _infer_market(f"{title} {core} {text[:400]}", symbols)
        tags = normalize_theme_tags(
            item.get("theme_tags") or item.get("tags") or item.get("factors") or item.get("themes")
        )
        if not tags:
            tags = _infer_theme_tags(market, f"{title} {core} {text[:400]}", symbols)
        claims.append(
            {
                "id": str(item.get("id") or _claim_id(text, meta, index)),
                "source_title": _first_text(item.get("source_title"), meta.title),
                "author": _first_text(item.get("author"), meta.author),
                "source_type": meta.source_type,
                "date": _first_text(item.get("date"), meta.date, _today()),
                "url": _first_text(item.get("url"), meta.url),
                "market": market,
                "title": title,
                "core_thesis": core or title,
                "contrarian_view": _first_text(
                    item.get("contrarian_view"),
                    item.get("bear_case"),
                    item.get("risk"),
                    "The catalyst may slip, or the market may already discount the base case.",
                ),
                "tickers": tickers,
                "timeframe": _first_text(item.get("timeframe"), item.get("horizon"), "6-12 months"),
                "suggested_observables": observables,
                "theme_tags": tags,
                "relationship": "new",
                "target_thesis_slug": None,
                "merge_rationale": _first_text(item.get("merge_rationale"), item.get("merge_reason")),
                "proposed_diff_summary": _first_text(item.get("proposed_diff_summary")),
                "triage_status": "pending",
            }
        )
    return {"claims": claims}


def _mock_extract(text: str, meta: SourceMeta) -> dict:
    symbols = _detect_tickers(text)
    lowered = text.lower()
    if any(token in lowered for token in ("vrt", "etn", "ceg", "interconnect", "switchgear", "hyperscaler")):
        if not symbols:
            symbols = ["VRT", "ETN"]
    elif any(token in lowered for token in ("copper", "fcx", "copx", "concentrate")):
        if not symbols:
            symbols = ["FCX", "COPX"]
    elif any(token in lowered for token in ("steepener", "tbt", "shy", "term premium", "2s30s")):
        if not symbols:
            symbols = ["TBT", "SHY"]
    elif any(token in lowered for token in ("uranium", "ccj", "ura", "reactor")):
        if not symbols:
            symbols = ["CCJ", "URA"]
    tickers = []
    for symbol in symbols:
        direction = "short" if symbol == "SHY" and "TBT" in symbols else "long"
        if any(token in lowered for token in (f"short {symbol.lower()}", f"sell {symbol.lower()}")):
            direction = "short"
        tickers.append({"ticker": symbol, "direction": direction})
    market = _infer_market(text, symbols)

    core = text.strip().split("\n\n")[0].strip()
    if len(core) > 420:
        core = core[:417] + "..."
    if not core:
        core = f"{meta.title}: extracted investment claim from the ingested source."

    claim = {
        "id": _claim_id(text, meta, 0),
        "source_title": meta.title,
        "author": meta.author,
        "source_type": meta.source_type,
        "date": meta.date or _today(),
        "url": meta.url,
        "market": market,
        "title": meta.title,
        "core_thesis": core,
        "contrarian_view": "The catalyst may slip, or the market may already discount the base case.",
        "tickers": tickers,
        "timeframe": "6-12 months",
        "theme_tags": _infer_theme_tags(market, text, symbols),
        "suggested_observables": [
            {
                "kind": "entry",
                "description": (
                    f"{symbols[0]} holds the proposed entry level for 3 sessions"
                    if symbols
                    else "The core mechanism is confirmed by a falsifiable entry trigger"
                ),
            },
            {
                "kind": "invalidation",
                "description": (
                    f"{symbols[0]} invalidation versus the thesis exit level"
                    if symbols
                    else "A falsifiable exit trigger tied to the core mechanism"
                ),
            },
        ],
        "relationship": "new",
        "target_thesis_slug": None,
        "merge_rationale": "",
        "proposed_diff_summary": "",
        "triage_status": "pending",
    }
    return {"claims": [claim]}


def extract_claims(text: str, meta: SourceMeta) -> tuple[list[InboxClaim], ExecutionMeta]:
    mock = _mock_extract(text, meta)
    result = complete_json(
        purpose="analyst.extract_claims",
        system_prompt=(
            "You are the Analyst Desk of a hedge fund. Extract at most 8 atomic investment claims "
            "from the source. Ignore banter and ads. Return ONLY a JSON object with this exact shape:\n"
            "{\n"
            '  "claims": [\n'
            "    {\n"
            '      "title": "short claim title",\n'
            '      "core_thesis": "2-3 sentence investment claim",\n'
            '      "contrarian_view": "strongest bear case",\n'
            '      "tickers": [{"ticker": "VRT", "direction": "long"}],\n'
            '      "timeframe": "6-12 months",\n'
            '      "theme_tags": ["ai-capex", "power-generation"],\n'
            '      "suggested_observables": [\n'
            '        {"kind": "entry", "description": "falsifiable entry criterion"},\n'
            '        {"kind": "invalidation", "description": "falsifiable exit criterion"}\n'
            "      ]\n"
            "    }\n"
            "  ]\n"
            "}\n"
            "Use those keys exactly. Do not use keys such as claim, merge_reason, or relationship. "
            "tickers must be objects with ticker and direction. direction is long or short. "
            "Use real listed symbols, not acronyms like FOMC or CAPEX. "
            "theme_tags must be 2-4 lowercase hyphenated exposure tags such as ai-capex, uranium, or us-rates. "
            "suggested_observables must be entry or exit criteria, including qualitative exits "
            "such as a Fed dot-plot shift. kind is entry or invalidation."
        ),
        user_prompt=f"META:\n{meta.model_dump_json()}\n\nSOURCE:\n{text}",
        response_model=ClaimsEnvelope,
        mock_override=mock,
        coerce=lambda payload: coerce_claims_envelope(payload, text, meta),
    )
    payload = result.data
    envelope = payload if isinstance(payload, ClaimsEnvelope) else ClaimsEnvelope.model_validate(payload)
    claims: list[InboxClaim] = []
    for index, claim in enumerate(envelope.claims):
        claim_id = claim.id if claim.id and claim.id != "claim-demo-1" else _claim_id(text, meta, index)
        claims.append(
            claim.model_copy(
                update={
                    "id": claim_id,
                    "source_title": claim.source_title or meta.title,
                    "author": claim.author or meta.author,
                    "source_type": meta.source_type,
                    "date": claim.date or meta.date or _today(),
                    "url": claim.url or meta.url,
                    "theme_tags": claim.theme_tags
                    or _infer_theme_tags(
                        claim.market,
                        f"{claim.title} {claim.core_thesis} {text[:400]}",
                        _claim_symbols(claim.tickers),
                    ),
                    "triage_status": "pending",
                }
            )
        )
    return claims, result.execution


def ingest_source(text: str, meta: SourceMeta) -> IngestResult:
    """Extract claims and persist pending inbox cards. Matching is a CIO action."""
    extracted, execution = extract_claims(text, meta)
    pending = [
        claim.model_copy(
            update={
                "relationship": "new",
                "target_thesis_slug": None,
                "merge_rationale": "",
                "proposed_diff_summary": "",
                "triage_status": "pending",
            }
        )
        for claim in extracted
    ]
    for claim in pending:
        save_inbox_claim(claim)
    return IngestResult(claims=pending, execution=execution)


def research_topic(query: str) -> ResearchMemo:
    mock = {
        "title": f"Draft memo: {query}",
        "market": "General",
        "core_thesis": f"{query} can support a structured thesis if the mechanism is scarce, falsifiable, and not fully priced.",
        "contrarian_view": "The topic may already be consensus, or the catalyst may lack a clean invalidation.",
        "tickers": _detect_tickers(query.upper()),
        "timeframe": "6-12 months",
        "theme_tags": ["research-draft"],
        "suggested_observables": ["Primary ticker breaks the proposed invalidation for 3 sessions"],
    }
    result = complete_json(
        purpose="analyst.research_topic",
        system_prompt="Draft a concise thesis memo as JSON matching the ResearchMemo schema.",
        user_prompt=query,
        response_model=ResearchMemo,
        mock_override=mock,
    )
    payload = result.data
    memo = payload if isinstance(payload, ResearchMemo) else ResearchMemo.model_validate(payload)
    return memo.model_copy(update={"execution": result.execution})


def _claim_source_text(claim: InboxClaim) -> str:
    lines = [claim.source_title, claim.author]
    if claim.url:
        lines.append(claim.url)
    lines.extend(["", claim.core_thesis, ""])
    return "\n".join(lines)


def _source_from_claim(claim: InboxClaim, stance: str) -> SourceRef:
    return SourceRef(
        id=f"src-{claim.id}",
        title=claim.source_title,
        author=claim.author,
        source_type=claim.source_type,
        date=claim.date,
        stance=stance,  # type: ignore[arg-type]
        summary=claim.core_thesis,
        url=claim.url,
    )


def _append_source(thesis: Thesis, source: SourceRef) -> list[SourceRef]:
    if any(existing.id == source.id for existing in thesis.sources):
        return thesis.sources
    return [*thesis.sources, source]


def _pending_claim(claim_id: str) -> InboxClaim:
    claim = load_inbox_claim(claim_id)
    if claim.triage_status != "pending":
        raise ValueError(f"Claim {claim_id} is already {claim.triage_status}")
    return claim


def _workspace_ready(slug: str) -> bool:
    return thesis_workspace_ready(slug)


def _observables_from_claim(slug: str, claim: InboxClaim, prefix: str) -> list[Observable]:
    observables: list[Observable] = []
    for index, item in enumerate(claim.suggested_observables):
        observables.append(
            Observable(
                id=f"{slug}-{prefix}-{index + 1}",
                kind=item.kind,
                description=item.description,
                rule_type="qualitative",
            )
        )
    return observables


def _create_thesis_from_pending_claim(claim: InboxClaim, *, origin_label: str) -> Thesis:
    now = _now()
    slug = _unique_slug(_slugify(claim.title))
    thesis = Thesis(
        slug=slug,
        title=claim.title,
        market=claim.market,
        theme_tags=claim.theme_tags
        or _infer_theme_tags(claim.market, f"{claim.title} {claim.core_thesis}", _claim_symbols(claim.tickers))
        or ["candidate"],
        status="watching",
        visibility="private",
        stance=_stance_from_legs(claim.tickers),  # type: ignore[arg-type]
        timeframe=claim.timeframe,
        core_thesis=claim.core_thesis,
        contrarian_view=claim.contrarian_view,
        positions=[
            Position(ticker=item.ticker, direction=item.direction, role="candidate expression")
            for item in claim.tickers
        ],
        observables=_observables_from_claim(slug, claim, "obs"),
        sources=[_source_from_claim(claim, "supports")],
        created_at=now,
        updated_at=now,
    )
    ensure_thesis_workspace(slug)
    save_thesis(thesis)
    save_source_text(slug, f"src-{claim.id}.txt", _claim_source_text(claim))
    append_changelog(
        slug,
        ChangelogEntry(
            ts=now,
            actor="cio",
            action="created_candidate",
            summary=f"CIO created candidate thesis from {origin_label} {claim.id}.",
        ),
    )
    if not _workspace_ready(slug):
        raise RuntimeError(f"Thesis workspace {slug} was not created completely")
    return thesis


def create_thesis_from_claim(claim_id: str) -> Thesis:
    """Create a new thesis workspace from a pending inbox claim."""
    claim = _pending_claim(claim_id)
    thesis = _create_thesis_from_pending_claim(claim, origin_label="inbox claim")
    save_inbox_claim(claim.model_copy(update={"triage_status": "approved"}))
    return thesis


def create_personal_thesis(payload: ThesisDraftRequest) -> Thesis:
    """Create a private watching thesis written by the CIO."""
    title = payload.title.strip()
    core = payload.core_thesis.strip()
    if not title:
        raise ValueError("Title is required")
    if not core:
        raise ValueError("Core thesis is required")
    now = _now()
    slug = _unique_slug(_slugify(title))
    tickers = [ticker.strip().upper() for ticker in payload.tickers if ticker.strip()]
    thesis = Thesis(
        slug=slug,
        title=title,
        market=payload.market.strip() or "General",
        theme_tags=payload.theme_tags
        or _infer_theme_tags(payload.market, f"{title} {core}", tickers)
        or ["personal"],
        status="watching",
        visibility="private",
        stance=payload.stance,
        timeframe=payload.timeframe.strip() or "6-12 months",
        core_thesis=core,
        contrarian_view=payload.contrarian_view.strip()
        or "The catalyst may slip, or the market may already discount the base case.",
        positions=[Position(ticker=ticker, role="personal expression") for ticker in tickers],
        observables=[],
        sources=[],
        created_at=now,
        updated_at=now,
    )
    ensure_thesis_workspace(slug)
    save_thesis(thesis)
    append_changelog(
        slug,
        ChangelogEntry(
            ts=now,
            actor="cio",
            action="created_personal",
            summary=f"CIO wrote personal thesis {slug}.",
        ),
    )
    if not _workspace_ready(slug):
        raise RuntimeError(f"Thesis workspace {slug} was not created completely")
    return thesis


def _append_merge_claim(claim: InboxClaim, payload: MergeAppendRequest) -> Thesis:
    """Append CIO-selected tickers and observables onto a running thesis."""
    thesis = load_thesis(payload.target_thesis_slug)
    now = _now()
    positions = list(thesis.positions)
    existing_tickers = {position.ticker.upper() for position in positions}
    claim_legs = {item.ticker.upper(): item for item in claim.tickers}
    added_tickers: list[str] = []
    for item in payload.tickers:
        symbol = item.ticker.strip().upper()
        if not symbol or symbol in existing_tickers:
            continue
        direction = item.direction or claim_legs.get(symbol, item).direction
        positions.append(Position(ticker=symbol, direction=direction, role=""))
        existing_tickers.add(symbol)
        added_tickers.append(f"{symbol} {direction}")

    observables = list(thesis.observables)
    existing_desc = {item.description for item in observables}
    added_observables: list[str] = []
    selected = payload.observables or []
    for index, item in enumerate(selected):
        description = item.description.strip()
        if not description or description in existing_desc:
            continue
        observables.append(
            Observable(
                id=f"{thesis.slug}-merge-{claim.id[-6:]}-{index + 1}",
                kind=item.kind,
                description=description,
                rule_type="qualitative",
            )
        )
        existing_desc.add(description)
        added_observables.append(description)

    sources = thesis.sources
    if payload.append_source:
        sources = _append_source(thesis, _source_from_claim(claim, "refines"))
        save_source_text(
            thesis.slug,
            f"src-{claim.id}.txt",
            _claim_source_text(claim),
        )

    core_thesis = thesis.core_thesis
    contrarian_view = thesis.contrarian_view
    if payload.append_core_thesis:
        core_thesis = _append_unique_text(thesis.core_thesis, claim.core_thesis)
    if payload.append_contrarian_view:
        contrarian_view = _append_unique_text(thesis.contrarian_view, claim.contrarian_view)

    merged_tags = normalize_theme_tags([*thesis.theme_tags, *claim.theme_tags])
    updated = thesis.model_copy(
        update={
            "core_thesis": core_thesis,
            "contrarian_view": contrarian_view,
            "positions": positions,
            "observables": observables,
            "sources": sources,
            "theme_tags": merged_tags or thesis.theme_tags,
            "updated_at": now,
        }
    )
    save_thesis(updated)
    extras: list[str] = []
    if payload.append_core_thesis and core_thesis != thesis.core_thesis:
        extras.append("core thesis")
    if payload.append_contrarian_view and contrarian_view != thesis.contrarian_view:
        extras.append("bear case")
    if added_tickers:
        extras.append(f"tickers {', '.join(added_tickers)}")
    if added_observables:
        extras.append(f"{len(added_observables)} observable(s)")
    if payload.append_source:
        extras.append("source citation")
    detail = ", ".join(extras) if extras else "no new fields"
    append_changelog(
        thesis.slug,
        ChangelogEntry(
            ts=now,
            actor="cio",
            action="merged_source",
            summary=f"CIO appended {detail} from '{claim.source_title}' into {thesis.slug}.",
        ),
    )
    return updated


def append_merge(claim_id: str, payload: MergeAppendRequest) -> Thesis:
    """Append CIO-selected tickers and observables onto a running thesis."""
    claim = _pending_claim(claim_id)
    updated = _append_merge_claim(claim, payload)
    save_inbox_claim(
        claim.model_copy(
            update={
                "triage_status": "approved",
                "relationship": "refines",
                "target_thesis_slug": updated.slug,
            }
        )
    )
    return updated


def apply_merge(claim_id: str) -> Thesis:
    """Backward-compatible create path. Auto-matching is no longer applied."""
    return create_thesis_from_claim(claim_id)


def discard_claim(claim_id: str) -> InboxClaim:
    claim = load_inbox_claim(claim_id)
    if claim.triage_status != "pending":
        raise ValueError(f"Claim {claim_id} is already {claim.triage_status}")
    discarded = claim.model_copy(update={"triage_status": "discarded"})
    save_inbox_claim(discarded)
    return discarded


def _aggregation_meta() -> SourceMeta:
    return SourceMeta(
        title="Aggregated theses",
        author="Analyst Desk",
        source_type="research",
        date=_today(),
    )


def _claims_related(left: InboxClaim, right: InboxClaim) -> bool:
    if set(left.theme_tags) & set(right.theme_tags):
        return True
    left_tickers = {item.ticker.upper() for item in left.tickers}
    right_tickers = {item.ticker.upper() for item in right.tickers}
    if left_tickers & right_tickers:
        return True
    left_market = left.market.strip().lower()
    right_market = right.market.strip().lower()
    return bool(left_market and left_market == right_market and left_market not in {"general"})


def _cluster_claims(claims: list[InboxClaim]) -> list[list[InboxClaim]]:
    parent = list(range(len(claims)))

    def find(index: int) -> int:
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    for i, left in enumerate(claims):
        for j in range(i + 1, len(claims)):
            if _claims_related(left, claims[j]):
                root_i, root_j = find(i), find(j)
                if root_i != root_j:
                    parent[root_j] = root_i

    grouped: dict[int, list[InboxClaim]] = {}
    for index, claim in enumerate(claims):
        grouped.setdefault(find(index), []).append(claim)
    return list(grouped.values())


def _merged_tickers(cluster: list[InboxClaim]) -> list[dict[str, str]]:
    tickers: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for claim in cluster:
        for item in claim.tickers:
            key = (item.ticker.upper(), item.direction)
            if key in seen:
                continue
            seen.add(key)
            tickers.append({"ticker": item.ticker.upper(), "direction": item.direction})
    return tickers


def _cluster_title(cluster: list[InboxClaim]) -> str:
    if len(cluster) == 1:
        return cluster[0].title
    tags = normalize_theme_tags([tag for claim in cluster for tag in claim.theme_tags])
    if tags:
        label = tags[0].replace("-", " ")
        return f"{label.title()} basket"
    return f"Aggregated: {cluster[0].title}"


def _cluster_core(cluster: list[InboxClaim]) -> str:
    if len(cluster) == 1:
        return cluster[0].core_thesis
    parts = [claim.core_thesis.strip() for claim in cluster if claim.core_thesis.strip()]
    directions = {item.direction for claim in cluster for item in claim.tickers}
    lead = (
        "Related extracted theses combine into one basket so the expression can hold several tickers together"
    )
    if directions == {"long", "short"}:
        lead += ", including both long and short legs for a more balanced book"
    lead += "."
    return f"{lead} " + " ".join(parts)


def _aggregated_id(cluster: list[InboxClaim]) -> str:
    digest = hashlib.sha1("|".join(sorted(claim.id for claim in cluster)).encode("utf-8")).hexdigest()
    return f"agg-{digest[:12]}"


def _cluster_to_claim(cluster: list[InboxClaim]) -> dict:
    tickers = _merged_tickers(cluster)
    symbols = [item["ticker"] for item in tickers]
    tags = normalize_theme_tags([tag for claim in cluster for tag in claim.theme_tags])
    observables: list[dict[str, str]] = []
    seen_obs: set[str] = set()
    for claim in cluster:
        for item in claim.suggested_observables:
            if item.description in seen_obs:
                continue
            seen_obs.add(item.description)
            observables.append({"kind": item.kind, "description": item.description})
    source_titles = []
    for claim in cluster:
        if claim.source_title not in source_titles:
            source_titles.append(claim.source_title)
    contrarian = " ".join(
        claim.contrarian_view.strip() for claim in cluster if claim.contrarian_view.strip()
    )
    market = cluster[0].market
    for claim in cluster[1:]:
        if claim.market and claim.market != market:
            market = "Multi-source"
            break
    return {
        "id": _aggregated_id(cluster),
        "source_title": " · ".join(source_titles) or "Aggregated theses",
        "author": "Analyst Desk",
        "source_type": "research",
        "date": _today(),
        "url": " · ".join(dict.fromkeys(claim.url for claim in cluster if claim.url)),
        "market": market or "General",
        "title": _cluster_title(cluster),
        "core_thesis": _cluster_core(cluster),
        "contrarian_view": contrarian
        or "The combined expression may still be crowded, or one leg may invalidate the basket.",
        "tickers": tickers,
        "timeframe": cluster[0].timeframe or "6-12 months",
        "theme_tags": tags or _infer_theme_tags(market, _cluster_core(cluster), symbols),
        "suggested_observables": observables,
        "relationship": "new",
        "target_thesis_slug": None,
        "merge_rationale": "",
        "proposed_diff_summary": (
            f"Merged {len(cluster)} extracted theses: " + "; ".join(claim.title for claim in cluster)
            if len(cluster) > 1
            else ""
        ),
        "triage_status": "pending",
        "source_claim_ids": [claim.id for claim in cluster],
    }


def _mock_aggregate(claims: list[InboxClaim]) -> dict:
    clusters = _cluster_claims(claims)
    labels = []
    for cluster in clusters:
        if len(cluster) == 1:
            labels.append(cluster[0].title)
        else:
            labels.append(" + ".join(claim.title for claim in cluster))
    merged_count = sum(1 for cluster in clusters if len(cluster) > 1)
    summary = (
        f"{len(claims)} pending extracted theses form {len(clusters)} aggregated expression"
        f"{'' if len(clusters) == 1 else 's'}."
    )
    if merged_count:
        summary += (
            f" {merged_count} cluster{'s' if merged_count != 1 else ''} combine related claims from different sources "
            "so the book can express a basket, including long and short legs when both appear."
        )
    else:
        summary += " No overlapping themes or tickers were strong enough to merge, so each extract stays its own candidate."
    return {
        "overview": {
            "summary": summary,
            "clusters": labels,
            "source_count": len(claims),
            "generated_at": _now(),
        },
        "claims": [_cluster_to_claim(cluster) for cluster in clusters],
    }


def coerce_aggregation_envelope(payload: dict, source_claims: list[InboxClaim]) -> dict:
    mock = _mock_aggregate(source_claims)
    overview_raw = payload.get("overview") or payload.get("situation") or payload.get("summary")
    if isinstance(overview_raw, str) and overview_raw.strip():
        overview = {
            "summary": overview_raw.strip(),
            "clusters": [],
            "source_count": len(source_claims),
            "generated_at": _now(),
        }
    elif isinstance(overview_raw, dict):
        overview = {
            "summary": _first_text(
                overview_raw.get("summary"),
                overview_raw.get("overview"),
                overview_raw.get("text"),
                mock["overview"]["summary"],
            ),
            "clusters": _string_list(overview_raw.get("clusters") or overview_raw.get("themes"))
            or mock["overview"]["clusters"],
            "source_count": len(source_claims),
            "generated_at": _now(),
        }
    else:
        overview = mock["overview"]

    raw_claims = payload.get("claims") or payload.get("aggregated_claims") or payload.get("theses")
    envelope = coerce_claims_envelope(
        {"claims": raw_claims} if isinstance(raw_claims, list) else payload,
        "",
        _aggregation_meta(),
    )
    source_ids = {claim.id for claim in source_claims}
    claims: list[dict] = []
    raw_items = raw_claims if isinstance(raw_claims, list) else []
    for index, item in enumerate(envelope["claims"]):
        raw_item = raw_items[index] if index < len(raw_items) and isinstance(raw_items[index], dict) else {}
        linked = [
            claim_id
            for claim_id in _string_list(raw_item.get("source_claim_ids") or raw_item.get("source_ids"))
            if claim_id in source_ids
        ]
        linked_claims = [claim for claim in source_claims if claim.id in linked]
        joined_url = " · ".join(dict.fromkeys(claim.url for claim in linked_claims if claim.url))
        digest = hashlib.sha1(
            f"{item.get('title')}|{'|'.join(linked) or index}".encode("utf-8")
        ).hexdigest()
        claims.append(
            {
                **item,
                "id": str(item.get("id") or f"agg-{digest[:12]}"),
                "source_title": item.get("source_title") or "Aggregated theses",
                "author": item.get("author") or "Analyst Desk",
                "source_type": "research",
                "date": item.get("date") or _today(),
                "url": item.get("url") or joined_url,
                "source_claim_ids": linked,
                "triage_status": "pending",
            }
        )
    if not claims:
        return mock
    if not overview.get("summary"):
        overview["summary"] = mock["overview"]["summary"]
    return {"overview": overview, "claims": claims}


def _pending_extracted_claims() -> list[InboxClaim]:
    return [claim for claim in list_inbox_claims() if claim.triage_status == "pending"]


def aggregate_extracted_claims() -> AggregationResult:
    """Cluster pending extracted theses into aggregated candidates plus an overview."""
    source_claims = _pending_extracted_claims()
    if not source_claims:
        raise ValueError("No pending extracted theses to aggregate")
    mock = _mock_aggregate(source_claims)
    compact = [
        {
            "id": claim.id,
            "source_title": claim.source_title,
            "url": claim.url,
            "title": claim.title,
            "market": claim.market,
            "core_thesis": claim.core_thesis,
            "contrarian_view": claim.contrarian_view,
            "tickers": [item.model_dump() for item in claim.tickers],
            "theme_tags": claim.theme_tags,
            "timeframe": claim.timeframe,
            "suggested_observables": [item.model_dump() for item in claim.suggested_observables],
        }
        for claim in source_claims
    ]
    result = complete_json(
        purpose="analyst.aggregate_claims",
        system_prompt=(
            "You are the Analyst Desk of a hedge fund. Cluster related extracted theses into aggregated "
            "candidate theses. Merge claims that share a theme, supply chain, or complementary tickers, "
            "especially when several sources discuss the same buildout. Prefer baskets of several tickers. "
            "Keep long and short legs when both appear so the expression can help leverage or delta neutrality. "
            "Do not invent tickers that are absent from the source claims. Leave unrelated claims as their own "
            "aggregated candidates. Return ONLY a JSON object with this exact shape:\n"
            "{\n"
            '  "overview": {\n'
            '    "summary": "2-4 sentence overview of the extracted book and how the clusters fit together",\n'
            '    "clusters": ["short cluster label"]\n'
            "  },\n"
            '  "claims": [\n'
            "    {\n"
            '      "title": "short aggregated title",\n'
            '      "core_thesis": "2-4 sentence combined investment claim",\n'
            '      "contrarian_view": "strongest bear case for the basket",\n'
            '      "tickers": [{"ticker": "VRT", "direction": "long"}],\n'
            '      "timeframe": "6-12 months",\n'
            '      "theme_tags": ["ai-capex"],\n'
            '      "market": "AI / Utilities",\n'
            '      "source_claim_ids": ["claim-id"],\n'
            '      "suggested_observables": [\n'
            '        {"kind": "entry", "description": "falsifiable entry criterion"},\n'
            '        {"kind": "invalidation", "description": "falsifiable exit criterion"}\n'
            "      ]\n"
            "    }\n"
            "  ]\n"
            "}\n"
            "overview is not a thesis. claims are triage candidates. source_claim_ids must use the input ids."
        ),
        user_prompt=f"PENDING EXTRACTED THESES:\n{compact}",
        response_model=AggregationEnvelope,
        mock_override=mock,
        coerce=lambda payload: coerce_aggregation_envelope(payload, source_claims),
    )
    payload = result.data
    envelope = payload if isinstance(payload, AggregationEnvelope) else AggregationEnvelope.model_validate(payload)
    overview = envelope.overview.model_copy(
        update={
            "source_count": len(source_claims),
            "generated_at": envelope.overview.generated_at or _now(),
            "summary": envelope.overview.summary or mock["overview"]["summary"],
        }
    )
    allowed_tickers = {item.ticker.upper() for claim in source_claims for item in claim.tickers}
    claims: list[AggregatedClaim] = []
    for index, claim in enumerate(envelope.claims):
        claim_id = claim.id if claim.id.startswith("agg-") else f"agg-{hashlib.sha1(f'{claim.title}|{index}'.encode()).hexdigest()[:12]}"
        tickers = [item for item in claim.tickers if item.ticker.upper() in allowed_tickers] if allowed_tickers else claim.tickers
        claims.append(
            claim.model_copy(
                update={
                    "id": claim_id,
                    "source_title": claim.source_title or "Aggregated theses",
                    "author": claim.author or "Analyst Desk",
                    "source_type": "research",
                    "date": claim.date or _today(),
                    "url": claim.url
                    or " · ".join(
                        dict.fromkeys(
                            source.url
                            for source in source_claims
                            if source.id in claim.source_claim_ids and source.url
                        )
                    ),
                    "tickers": tickers,
                    "triage_status": "pending",
                    "relationship": "new",
                    "target_thesis_slug": None,
                }
            )
        )
    book = AggregationBook(overview=overview, claims=claims, execution=result.execution)
    save_aggregation_book(book)
    return AggregationResult(book=book, execution=result.execution)


def _load_aggregated_claim(claim_id: str) -> AggregatedClaim:
    book = load_aggregation_book()
    for claim in book.claims:
        if claim.id == claim_id:
            return claim
    raise StorageError(f"Missing aggregated claim {claim_id}")


def _save_aggregated_claim(claim: AggregatedClaim) -> None:
    book = load_aggregation_book()
    claims = [claim if item.id == claim.id else item for item in book.claims]
    if all(item.id != claim.id for item in book.claims):
        raise StorageError(f"Missing aggregated claim {claim.id}")
    save_aggregation_book(book.model_copy(update={"claims": claims}))


def _pending_aggregated_claim(claim_id: str) -> AggregatedClaim:
    claim = _load_aggregated_claim(claim_id)
    if claim.triage_status != "pending":
        raise ValueError(f"Aggregated claim {claim_id} is already {claim.triage_status}")
    return claim


def create_thesis_from_aggregated_claim(claim_id: str) -> Thesis:
    claim = _pending_aggregated_claim(claim_id)
    thesis = _create_thesis_from_pending_claim(claim, origin_label="aggregated claim")
    _save_aggregated_claim(claim.model_copy(update={"triage_status": "approved"}))
    return thesis


def append_aggregated_merge(claim_id: str, payload: MergeAppendRequest) -> Thesis:
    claim = _pending_aggregated_claim(claim_id)
    updated = _append_merge_claim(claim, payload)
    _save_aggregated_claim(
        claim.model_copy(
            update={
                "triage_status": "approved",
                "relationship": "refines",
                "target_thesis_slug": updated.slug,
            }
        )
    )
    return updated


def discard_aggregated_claim(claim_id: str) -> AggregatedClaim:
    claim = _pending_aggregated_claim(claim_id)
    discarded = claim.model_copy(update={"triage_status": "discarded"})
    _save_aggregated_claim(discarded)
    return discarded
