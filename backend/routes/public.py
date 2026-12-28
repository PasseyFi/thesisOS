"""Public showcase and handle portfolio pages."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from backend.config import LOCAL_USER_ID, SHOWCASE_HANDLE
from backend.storage import showcase_user_id
from backend.models import (
    ChangelogEntry,
    PortfolioRiskReport,
    PublicPortfolioPage,
    PublicThesisCard,
    Thesis,
)
from backend.risk_engine import compute_portfolio_risk
from backend.storage import (
    StorageError,
    as_user,
    list_public_theses,
    list_theses_for,
    load_changelog_for,
    load_portfolio_for,
    load_profile,
    load_profile_by_handle,
)

router = APIRouter(prefix="/api/public", tags=["public"])


def _public_page(handle: str) -> PublicPortfolioPage:
    try:
        profile = load_profile_by_handle(handle)
    except StorageError as exc:
        raise HTTPException(status_code=404, detail="Portfolio is private or unknown") from exc
    if handle != SHOWCASE_HANDLE and not profile.portfolio_public:
        raise HTTPException(status_code=404, detail="Portfolio is private or unknown")
    user_id = showcase_user_id() if handle == SHOWCASE_HANDLE else profile.user_id
    theses = [thesis for thesis in list_theses_for(user_id) if thesis.visibility == "public"]
    portfolio = load_portfolio_for(user_id)
    public_slugs = {thesis.slug for thesis in theses}
    allocations = [row for row in portfolio.allocations if row.thesis_slug in public_slugs]
    invested = round(sum(row.size_pct for row in allocations), 4)
    public_portfolio = portfolio.model_copy(
        update={
            "allocations": allocations,
            "cash_pct": round(max(0.0, 100.0 - invested), 4),
            "nav": 100_000.0,
        }
    )
    changelog: list[ChangelogEntry] = []
    for thesis in theses:
        changelog.extend(load_changelog_for(user_id, thesis.slug)[-5:])
    changelog.sort(key=lambda item: item.ts, reverse=True)
    risk: PortfolioRiskReport | None = None
    try:
        with as_user(user_id):
            risk = compute_portfolio_risk(theses, public_portfolio)
    except Exception:  # noqa: BLE001 — public page still renders without live risk
        risk = None
    return PublicPortfolioPage(
        handle=profile.handle,
        display_name=profile.display_name or profile.handle,
        portfolio=public_portfolio,
        theses=theses,
        risk=risk,
        changelog=changelog[:20],
    )


def _card(owner_id: str, thesis: Thesis) -> PublicThesisCard:
    try:
        profile = load_profile(owner_id)
        handle = profile.handle
        display_name = profile.display_name or profile.handle
    except StorageError:
        handle = "local" if owner_id == LOCAL_USER_ID else owner_id
        display_name = handle
    return PublicThesisCard(
        slug=thesis.slug,
        title=thesis.title,
        market=thesis.market,
        stance=thesis.stance,
        status=thesis.status,
        theme_tags=thesis.theme_tags,
        core_thesis=thesis.core_thesis,
        updated_at=thesis.updated_at,
        handle=handle,
        display_name=display_name,
    )


@router.get("/theses", response_model=list[PublicThesisCard])
def get_public_theses(limit: int = Query(default=12, ge=1, le=50)) -> list[PublicThesisCard]:
    cards: list[PublicThesisCard] = []
    for owner_id, thesis in list_public_theses():
        if thesis.visibility != "public":
            continue
        cards.append(_card(owner_id, thesis))
        if len(cards) >= limit:
            break
    return cards


@router.get("/portfolio/showcase", response_model=PublicPortfolioPage)
def get_showcase_portfolio() -> PublicPortfolioPage:
    return _public_page(SHOWCASE_HANDLE)


@router.get("/portfolio/{handle}", response_model=PublicPortfolioPage)
def get_public_portfolio(handle: str) -> PublicPortfolioPage:
    return _public_page(handle.strip().lower())
