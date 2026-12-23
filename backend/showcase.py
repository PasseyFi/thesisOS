"""Seed the public showcase account from the local demo workspaces."""

from __future__ import annotations

from backend.config import SHOWCASE_HANDLE, storage_backend
from backend.models import Portfolio
from backend.storage import (
    append_changelog,
    as_user,
    ensure_profile,
    load_changelog,
    save_portfolio,
    save_profile,
    save_source_text,
    save_thesis,
    showcase_user_id,
    thesis_exists,
)
from backend.storage_file import (
    list_source_files,
    list_thesis_slugs,
    load_changelog as load_file_changelog,
    load_portfolio as load_file_portfolio,
    load_source_text as load_file_source_text,
    load_thesis as load_file_thesis,
)

SHOWCASE_SLUGS = (
    "ai-power-bottleneck",
    "copper-structural-deficit",
    "uranium-term-contracting-deficit",
    "tactical-long-us-treasuries-on-turbulence-bull-flattening",
)


def seed_showcase_data() -> None:
    """Populate the public showcase account with polished demo theses."""
    if storage_backend() == "file":
        return
    showcase_id = showcase_user_id()
    ensure_profile(showcase_id, handle=SHOWCASE_HANDLE, display_name="Showcase Fund")
    available = set(list_thesis_slugs())
    with as_user(showcase_id):
        for slug in SHOWCASE_SLUGS:
            if slug not in available:
                continue
            thesis = load_file_thesis(slug).model_copy(update={"visibility": "public"})
            already_seeded = thesis_exists(slug)
            save_thesis(thesis)
            if not already_seeded or not load_changelog(slug):
                for entry in load_file_changelog(slug):
                    append_changelog(slug, entry)
            for filename in list_source_files(slug):
                save_source_text(slug, filename, load_file_source_text(slug, filename))
        try:
            portfolio = load_file_portfolio()
        except Exception:  # noqa: BLE001 — showcase still seeds theses if the book is missing
            portfolio = Portfolio(cash_pct=100.0, allocations=[], updated_at="")
        save_portfolio(portfolio)
        profile = ensure_profile(showcase_id, handle=SHOWCASE_HANDLE, display_name="Showcase Fund")
        save_profile(profile.model_copy(update={"portfolio_public": True, "handle": SHOWCASE_HANDLE}))
