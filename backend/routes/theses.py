"""Thesis CRUD and CIO desk actions."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse

from backend.desks.analyst import create_personal_thesis
from backend.desks.red_team import stress_test_thesis
from backend.desks.research import build_ic_case, render_dossier_html
from backend.market_data import build_thesis_charts
from backend.desks.risk_pm import evaluate_portfolio_fit
from backend.desks.watchtower import interrogate_thesis
from backend.llm import LLMError, consume_hosted_run
from backend.models import (
    ChangelogEntry,
    CloseRequest,
    Observable,
    Portfolio,
    PortfolioAllocation,
    Position,
    PublicThesisDossier,
    RedTeamReport,
    RiskPMReport,
    SizeRequest,
    Thesis,
    ThesisCharts,
    ThesisDeleteResponse,
    ThesisDraftRequest,
    ThesisPatch,
    WatchtowerReport,
    normalize_theme_tags,
)
from backend.risk_engine import compute_thesis_vol
from backend.storage import (
    StorageError,
    append_changelog,
    copy_thesis_sources,
    list_theses,
    load_changelog,
    load_portfolio,
    load_thesis,
    find_public_thesis,
    load_changelog_for,
    copy_thesis_sources_from,
    delete_thesis,
    save_artifact_text,
    save_portfolio,
    save_thesis,
    slug_taken,
    thesis_exists,
)

router = APIRouter(prefix="/api/theses", tags=["theses"])


def _now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load(slug: str) -> Thesis:
    try:
        return load_thesis(slug)
    except StorageError as exc:
        found = find_public_thesis(slug)
        if found is not None:
            return found[1]
        raise HTTPException(status_code=404, detail=str(exc)) from exc


def _owned(slug: str) -> Thesis:
    try:
        return load_thesis(slug)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=f"Unknown thesis {slug}") from exc


def _sync_portfolio(thesis: Thesis, now: str) -> Portfolio:
    portfolio = load_portfolio()
    size = round(sum(position.size_pct for position in thesis.positions), 4)
    allocations = [row for row in portfolio.allocations if row.thesis_slug != thesis.slug]
    if thesis.status in {"active", "watching", "candidate"} and size > 0:
        allocations.append(PortfolioAllocation(thesis_slug=thesis.slug, size_pct=size))
    invested = round(sum(row.size_pct for row in allocations), 4)
    if invested > 100.0001:
        raise HTTPException(status_code=400, detail="Portfolio allocations exceed 100%")
    updated = portfolio.model_copy(
        update={
            "cash_pct": round(100.0 - invested, 4),
            "allocations": allocations,
            "updated_at": now,
        }
    )
    save_portfolio(updated)
    return updated


@router.get("", response_model=list[Thesis])
def get_theses() -> list[Thesis]:
    return list_theses()


@router.post("/draft", response_model=Thesis)
def create_draft_thesis(payload: ThesisDraftRequest) -> Thesis:
    try:
        return create_personal_thesis(payload)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _readable_thesis(slug: str) -> tuple[Thesis, list[ChangelogEntry], bool]:
    """Return a thesis the caller may read, its changelog, and whether they own it."""
    try:
        thesis = load_thesis(slug)
        return thesis, load_changelog(slug), True
    except StorageError:
        found = find_public_thesis(slug)
        if found is None:
            raise HTTPException(status_code=404, detail=f"Unknown thesis {slug}")
        owner_id, thesis = found
        if thesis.visibility != "public":
            raise HTTPException(status_code=404, detail="This dossier is private")
        return thesis, load_changelog_for(owner_id, slug), False


@router.get("/{slug}/export-html", response_class=HTMLResponse)
def export_thesis_html(slug: str) -> HTMLResponse:
    thesis, changelog, owned = _readable_thesis(slug)
    if not owned and thesis.visibility != "public":
        raise HTTPException(status_code=404, detail="This dossier is private")
    try:
        charts = build_thesis_charts(thesis)
    except Exception:  # noqa: BLE001 — dossier still exports if quotes fail
        charts = ThesisCharts()
    document = render_dossier_html(
        thesis,
        charts,
        changelog=changelog,
        thesis_vol_pct=compute_thesis_vol(thesis),
    )
    if owned:
        save_artifact_text(slug, "dossier.html", document)
    return HTMLResponse(content=document)


@router.get("/{slug}/charts", response_model=ThesisCharts)
def get_thesis_charts(slug: str) -> ThesisCharts:
    thesis = _load(slug)
    return build_thesis_charts(thesis)


def _last_checked(thesis: Thesis) -> str | None:
    stamps = [item.last_checked for item in thesis.observables if item.last_checked]
    if stamps:
        return max(stamps)
    return thesis.updated_at


@router.get("/{slug}/dossier", response_model=PublicThesisDossier)
def get_public_dossier(slug: str) -> PublicThesisDossier:
    owner_id = None
    try:
        thesis = load_thesis(slug)
        changelog = load_changelog(slug)
    except StorageError:
        found = find_public_thesis(slug)
        if found is None:
            raise HTTPException(status_code=404, detail=f"Unknown thesis {slug}")
        owner_id, thesis = found
        changelog = load_changelog_for(owner_id, slug)
    if thesis.visibility != "public":
        raise HTTPException(status_code=404, detail="This dossier is private")
    try:
        charts = build_thesis_charts(thesis)
    except Exception:  # noqa: BLE001
        charts = ThesisCharts()
    del owner_id
    return PublicThesisDossier(
        thesis=thesis,
        charts=charts,
        changelog=changelog,
        thesis_vol_pct=compute_thesis_vol(thesis),
        last_checked=_last_checked(thesis),
    )


@router.get("/{slug}", response_model=Thesis)
def get_thesis(slug: str) -> Thesis:
    return _owned(slug)


@router.get("/{slug}/changelog", response_model=list[ChangelogEntry])
def get_changelog(slug: str) -> list[ChangelogEntry]:
    if not thesis_exists(slug):
        raise HTTPException(status_code=404, detail=f"Unknown thesis {slug}")
    return load_changelog(slug)


@router.post("", response_model=Thesis)
def create_thesis(thesis: Thesis) -> Thesis:
    if thesis_exists(thesis.slug):
        raise HTTPException(status_code=409, detail=f"Thesis {thesis.slug} already exists")
    now = _now()
    created = thesis.model_copy(
        update={"created_at": thesis.created_at or now, "updated_at": now, "visibility": "private"}
    )
    save_thesis(created)
    append_changelog(
        created.slug,
        ChangelogEntry(ts=now, actor="cio", action="thesis_opened", summary=f"CIO created {created.slug}."),
    )
    return created


def _normalize_positions(positions: list[Position]) -> list[Position]:
    seen: set[str] = set()
    normalized: list[Position] = []
    for position in positions:
        ticker = position.ticker.strip().upper()
        if not ticker:
            raise HTTPException(status_code=400, detail="Ticker is required")
        if ticker in seen:
            raise HTTPException(status_code=400, detail=f"Duplicate ticker {ticker}")
        if position.size_pct < 0:
            raise HTTPException(status_code=400, detail="Position size cannot be negative")
        seen.add(ticker)
        normalized.append(position.model_copy(update={"ticker": ticker}))
    return normalized


def _normalize_observables(slug: str, incoming: list[Observable], existing: list[Observable]) -> list[Observable]:
    previous = {item.id: item for item in existing}
    seen: set[str] = set()
    normalized: list[Observable] = []
    for index, item in enumerate(incoming):
        description = item.description.strip()
        if not description:
            raise HTTPException(status_code=400, detail="Observable description is required")
        observable_id = item.id.strip() or f"{slug}-edit-{index + 1}"
        if observable_id in seen:
            observable_id = f"{slug}-edit-{index + 1}-{len(seen) + 1}"
        seen.add(observable_id)
        prior = previous.get(item.id)
        update = {"id": observable_id, "description": description}
        if prior is None:
            update.update({"status": "holding", "evidence": "", "last_checked": None})
        normalized.append(item.model_copy(update=update))
    return normalized


@router.patch("/{slug}", response_model=Thesis)
def patch_thesis(slug: str, payload: ThesisPatch) -> Thesis:
    thesis = _owned(slug)
    now = _now()
    updates: dict[str, object] = {"updated_at": now}
    notes: list[str] = []

    if payload.title is not None:
        title = payload.title.strip()
        if not title:
            raise HTTPException(status_code=400, detail="Title cannot be empty")
        updates["title"] = title
        notes.append("title")

    if payload.core_thesis is not None:
        core = payload.core_thesis.strip()
        if not core:
            raise HTTPException(status_code=400, detail="Core thesis cannot be empty")
        updates["core_thesis"] = core
        notes.append("core thesis")

    if payload.contrarian_view is not None:
        bear = payload.contrarian_view.strip()
        if not bear:
            raise HTTPException(status_code=400, detail="Thesis invalidation cannot be empty")
        updates["contrarian_view"] = bear
        notes.append("thesis invalidation")

    if payload.theme_tags is not None:
        updates["theme_tags"] = normalize_theme_tags(payload.theme_tags) or thesis.theme_tags
        notes.append("tags")

    if payload.observables is not None:
        updates["observables"] = _normalize_observables(slug, payload.observables, thesis.observables)
        notes.append("observables")

    if payload.positions is not None:
        updates["positions"] = _normalize_positions(payload.positions)
        notes.append("tickers")

    if payload.conviction is not None:
        updates["conviction"] = payload.conviction
        notes.append("conviction")

    if payload.visibility is not None:
        updates["visibility"] = payload.visibility
        notes.append("visibility")

    if payload.status is not None:
        if thesis.status not in {"candidate", "watching", "active"}:
            raise HTTPException(status_code=400, detail="Closed theses cannot change book status")
        if payload.status not in {"watching", "active"}:
            raise HTTPException(status_code=400, detail="Book status must be watching or active")
        updates["status"] = payload.status
        notes.append("status")

    if len(notes) == 0:
        raise HTTPException(status_code=400, detail="No thesis fields to update")

    updated = thesis.model_copy(update=updates)
    save_thesis(updated)
    if payload.positions is not None:
        _sync_portfolio(updated, now)
    append_changelog(
        slug,
        ChangelogEntry(
            ts=now,
            actor="cio",
            action="thesis_edited",
            summary=f"CIO edited {', '.join(notes)} on {slug}.",
        ),
    )
    return updated


@router.post("/{slug}/red-team", response_model=RedTeamReport)
def run_red_team(slug: str) -> RedTeamReport:
    thesis = _owned(slug)
    try:
        report = stress_test_thesis(thesis)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    now = _now()
    existing_ids = {item.id for item in thesis.observables}
    observables = list(thesis.observables)
    for proposed in report.proposed_observables:
        if proposed.id not in existing_ids:
            observables.append(proposed)
    updated = thesis.model_copy(
        update={
            "red_team_summary": report.red_team_summary,
            "contrarian_view": report.contrarian_view or thesis.contrarian_view,
            "observables": observables,
            "updated_at": now,
        }
    )
    save_thesis(updated)
    save_artifact_text(slug, "red_team_report.json", report.model_dump_json(indent=2) + "\n")
    append_changelog(
        slug,
        ChangelogEntry(
            ts=now,
            actor="red_team",
            action="red_team_run",
            summary=report.red_team_summary,
        ),
    )
    return report


@router.post("/{slug}/risk-check", response_model=RiskPMReport)
def run_risk_check(slug: str) -> RiskPMReport:
    thesis = _owned(slug)
    try:
        report = evaluate_portfolio_fit(thesis, load_portfolio())
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    now = _now()
    save_thesis(thesis.model_copy(update={"risk_pm_notes": report.risk_pm_notes, "updated_at": now}))
    save_artifact_text(slug, "risk_pm_report.json", report.model_dump_json(indent=2) + "\n")
    append_changelog(
        slug,
        ChangelogEntry(ts=now, actor="risk_pm", action="risk_check", summary=report.risk_pm_notes),
    )
    return report


@router.post("/{slug}/watchtower", response_model=WatchtowerReport)
def run_watchtower(slug: str) -> WatchtowerReport:
    thesis = _owned(slug)
    consume_hosted_run()
    try:
        report = interrogate_thesis(thesis)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    now = _now()
    save_thesis(thesis.model_copy(update={"observables": report.observables, "updated_at": now}))
    save_artifact_text(slug, "watchtower_report.json", report.model_dump_json(indent=2) + "\n")
    action = "invalidation_broken" if report.alert else "watchtower_run"
    summary = report.alert_summary or f"Observables agent checked {len(report.observables)} observables on {slug}."
    append_changelog(
        slug,
        ChangelogEntry(ts=now, actor="watchtower", action=action, summary=summary),
    )
    return report


@router.post("/{slug}/build-ic-case", response_model=Thesis)
def post_build_ic_case(slug: str) -> Thesis:
    thesis = _owned(slug)
    consume_hosted_run()
    try:
        built = build_ic_case(thesis)
    except LLMError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    save_thesis(built)
    save_artifact_text(slug, "ic_case.json", built.model_dump_json(indent=2) + "\n")
    try:
        charts = build_thesis_charts(built)
    except Exception:  # noqa: BLE001
        charts = ThesisCharts()
    save_artifact_text(
        slug,
        "dossier.html",
        render_dossier_html(built, charts, changelog=load_changelog(slug), thesis_vol_pct=compute_thesis_vol(built)),
    )
    append_changelog(
        slug,
        ChangelogEntry(
            ts=built.updated_at,
            actor="research",
            action="ic_case_built",
            summary=f"Research agent built the IC case for {built.title}.",
        ),
    )
    return built


@router.post("/{slug}/size", response_model=Thesis)
def size_thesis(slug: str, payload: SizeRequest) -> Thesis:
    thesis = _owned(slug)
    now = _now()
    by_ticker = {position.ticker.upper(): position for position in payload.positions}
    positions = []
    for position in thesis.positions:
        incoming = by_ticker.get(position.ticker.upper())
        if incoming is None:
            positions.append(position)
        else:
            positions.append(position.model_copy(update={"size_pct": incoming.size_pct, "direction": incoming.direction}))
    existing = {position.ticker.upper() for position in thesis.positions}
    for ticker, incoming in by_ticker.items():
        if ticker not in existing:
            positions.append(incoming)
    if any(position.size_pct < 0 for position in positions):
        raise HTTPException(status_code=400, detail="Position size cannot be negative")
    updated = thesis.model_copy(update={"positions": positions, "updated_at": now, "status": "active" if thesis.status == "candidate" else thesis.status})
    save_thesis(updated)
    _sync_portfolio(updated, now)
    size = sum(position.size_pct for position in updated.positions)
    append_changelog(
        slug,
        ChangelogEntry(
            ts=now,
            actor="cio",
            action="sized_position",
            summary=f"CIO sized {slug} to {size:.1f}% of the book.",
        ),
    )
    return updated


@router.post("/{slug}/fork", response_model=Thesis)
def fork_thesis(slug: str) -> Thesis:
    source_owner = None
    try:
        source = load_thesis(slug)
    except StorageError:
        found = find_public_thesis(slug)
        if found is None:
            raise HTTPException(status_code=404, detail=f"Unknown thesis {slug}")
        source_owner, source = found
        if source.visibility != "public":
            raise HTTPException(status_code=404, detail="This dossier is private")
    now = _now()
    new_slug = ""
    for _attempt in range(8):
        candidate = f"{slug}-fork-{secrets.token_hex(3)}"
        if not slug_taken(candidate):
            new_slug = candidate
            break
    if not new_slug:
        raise HTTPException(status_code=500, detail="Could not allocate a fork slug")
    positions = [position.model_copy(update={"size_pct": 0.0}) for position in source.positions]
    forked = source.model_copy(
        update={
            "slug": new_slug,
            "status": "watching",
            "locked": False,
            "forked_from": slug,
            "visibility": "private",
            "positions": positions,
            "created_at": now,
            "updated_at": now,
            "close_note": None,
        }
    )
    save_thesis(forked)
    if source_owner is None:
        copy_thesis_sources(slug, new_slug)
    else:
        copy_thesis_sources_from(source_owner, slug, new_slug)
    append_changelog(
        new_slug,
        ChangelogEntry(
            ts=now,
            actor="cio",
            action="forked_thesis",
            summary=f"Forked {slug} into {new_slug} at 0% size for a new book.",
        ),
    )
    return forked


@router.post("/{slug}/close", response_model=Thesis)
def close_thesis(slug: str, payload: CloseRequest) -> Thesis:
    thesis = _owned(slug)
    now = _now()
    closed = thesis.model_copy(
        update={
            "status": payload.status,
            "close_note": payload.close_note,
            "updated_at": now,
            "positions": [position.model_copy(update={"size_pct": 0.0}) for position in thesis.positions],
        }
    )
    save_thesis(closed)
    _sync_portfolio(closed, now)
    append_changelog(
        slug,
        ChangelogEntry(
            ts=now,
            actor="cio",
            action="thesis_closed",
            summary=payload.close_note,
        ),
    )
    return closed


@router.delete("/{slug}", response_model=ThesisDeleteResponse)
def delete_watching_thesis(slug: str) -> ThesisDeleteResponse:
    thesis = _owned(slug)
    if thesis.status not in {"watching", "candidate"}:
        raise HTTPException(
            status_code=400,
            detail="Only watching or candidate theses can be deleted. Close an active thesis instead.",
        )
    now = _now()
    portfolio = load_portfolio()
    allocations = [row for row in portfolio.allocations if row.thesis_slug != slug]
    invested = round(sum(row.size_pct for row in allocations), 4)
    save_portfolio(
        portfolio.model_copy(
            update={
                "cash_pct": round(100.0 - invested, 4),
                "allocations": allocations,
                "updated_at": now,
            }
        )
    )
    try:
        delete_thesis(slug)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return ThesisDeleteResponse(slug=slug, deleted=True)
