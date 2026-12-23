"""Risk / PM Desk: book-level overlap, cash, and sizing guidance. Never mutates portfolio.json."""

from __future__ import annotations

from backend.llm import complete_json
from backend.models import Portfolio, RiskPMReport, Thesis
from backend.storage import list_theses


def _allocation_map(portfolio: Portfolio) -> dict[str, float]:
    return {row.thesis_slug: row.size_pct for row in portfolio.allocations}


def _overlap_flags(thesis: Thesis, portfolio: Portfolio) -> tuple[list[str], float]:
    allocations = _allocation_map(portfolio)
    flags: list[str] = []
    book = [item for item in list_theses() if item.status in {"active", "watching", "candidate"}]
    thesis_tickers = {position.ticker.upper() for position in thesis.positions}
    thesis_tags = {tag.lower() for tag in thesis.theme_tags}

    ticker_overlap_pct = 0.0
    tag_overlap_pct = 0.0
    for other in book:
        if other.slug == thesis.slug:
            continue
        other_size = allocations.get(other.slug, sum(position.size_pct for position in other.positions))
        shared_tickers = thesis_tickers & {position.ticker.upper() for position in other.positions}
        shared_tags = thesis_tags & {tag.lower() for tag in other.theme_tags}
        if shared_tickers:
            ticker_overlap_pct += other_size
            flags.append(
                f"Ticker overlap with {other.slug}: {', '.join(sorted(shared_tickers))} "
                f"({other_size:.1f}% of book)."
            )
        if shared_tags:
            tag_overlap_pct += other_size
            flags.append(
                f"Theme overlap with {other.slug}: {', '.join(sorted(shared_tags))} "
                f"({other_size:.1f}% of book)."
            )

    own_size = allocations.get(thesis.slug, sum(position.size_pct for position in thesis.positions))
    factor_pct = own_size + tag_overlap_pct
    if thesis.theme_tags:
        flags.append(
            f"Adding or keeping this sleeve puts {factor_pct:.1f}% of the book on {thesis.theme_tags[0]}."
        )
    if portfolio.cash_pct < 25:
        flags.append(f"Cash is {portfolio.cash_pct:.1f}%, below the 25% reserve.")
    else:
        flags.append(f"Cash is {portfolio.cash_pct:.1f}%.")
    return flags, factor_pct


def evaluate_portfolio_fit(thesis: Thesis, portfolio: Portfolio) -> RiskPMReport:
    flags, factor_pct = _overlap_flags(thesis, portfolio)
    cash = portfolio.cash_pct
    high = 16.0 if factor_pct >= 30 or cash < 25 else 24.0
    low = 8.0
    if cash < 10:
        high = min(high, 8.0)
        low = 0.0
    trim = (
        "Trim the most crowded overlapping sleeve before increasing gross."
        if factor_pct >= 30
        else "No trim required if the recommended range is respected and cash stays above 25%."
    )
    notes = (
        f"{thesis.title} versus the active book: cash {cash:.1f}%. "
        f"Recommended size {low:.0f}-{high:.0f}%. {trim} "
        + " ".join(flags)
    )
    mock = {
        "thesis_slug": thesis.slug,
        "overlap_flags": flags,
        "cash_pct": cash,
        "recommended_size_pct_low": low,
        "recommended_size_pct_high": high,
        "trim_guidance": trim,
        "risk_pm_notes": notes,
    }
    result = complete_json(
        purpose="risk_pm.evaluate_fit",
        system_prompt=(
            "You are the Risk/PM Desk. Evaluate the thesis against the book. "
            "Return JSON matching RiskPMReport. Do not invent portfolio mutations."
        ),
        user_prompt=f"THESIS:\n{thesis.model_dump_json()}\n\nPORTFOLIO:\n{portfolio.model_dump_json()}\n\nFLAGS:\n{flags}",
        response_model=RiskPMReport,
        mock_override=mock,
    )
    payload = result.data
    report = payload if isinstance(payload, RiskPMReport) else RiskPMReport.model_validate(payload)
    return report.model_copy(
        update={
            "thesis_slug": thesis.slug,
            "cash_pct": cash,
            "overlap_flags": flags,
            "execution": result.execution,
        }
    )
