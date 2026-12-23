"""Red Team Desk: adversarial stress-test. Returns a report; does not size or overwrite silently."""

from __future__ import annotations

from backend.llm import complete_json
from backend.models import Observable, RedTeamReport, Thesis


def _primary_ticker(thesis: Thesis) -> str | None:
    if thesis.positions:
        return thesis.positions[0].ticker
    for observable in thesis.observables:
        if observable.ticker:
            return observable.ticker
    return None


def _mock_report(thesis: Thesis) -> dict:
    ticker = _primary_ticker(thesis) or "SPY"
    invalidation = next((item.invalidation_price for item in thesis.positions if item.invalidation_price), None)
    observables = [
        Observable(
            id=f"{thesis.slug}-rt-drawdown",
            kind="invalidation",
            description=f"{ticker} closes 15% below its 60-session high.",
            rule_type="price_rule",
            ticker=ticker,
            operator="pct_below_high",
            threshold=15.0,
            days=60,
        ).model_dump()
    ]
    if invalidation is not None:
        observables.append(
            Observable(
                id=f"{thesis.slug}-rt-invalidation-price",
                kind="invalidation",
                description=f"{ticker} closes below the locked invalidation price {invalidation} for 3 sessions.",
                rule_type="price_rule",
                ticker=ticker,
                operator="lt",
                threshold=float(invalidation),
                days=3,
            ).model_dump()
        )
    crowding = (
        f"{thesis.title} is exposed to crowding in {', '.join(p.ticker for p in thesis.positions) or ticker}. "
        "If the sleeve has already re-rated, a single disappointing print can hit every correlated name together."
    )
    positioning = (
        "Positioning risk is highest where the thesis expression is a liquid, well-owned factor. "
        "Gross should not rise until the invalidation observables are locked."
    )
    bear = thesis.contrarian_view or (
        f"The market may already discount the {thesis.market} mechanism, leaving asymmetric downside if the catalyst slips."
    )
    priced_in = (
        f"The tape may already price the base-case path for {thesis.title}. "
        "Variant perception has to rest on timing or a neglected bottleneck, not the headline narrative."
    )
    summary = f"{crowding} {bear}"
    return {
        "thesis_slug": thesis.slug,
        "crowding_risks": crowding,
        "positioning_risks": positioning,
        "bear_case": bear,
        "priced_in": priced_in,
        "red_team_summary": summary,
        "contrarian_view": bear,
        "proposed_observables": observables,
    }


def stress_test_thesis(thesis: Thesis) -> RedTeamReport:
    mock = _mock_report(thesis)
    result = complete_json(
        purpose="red_team.stress_test",
        system_prompt=(
            "You are the Red Team Desk. Attack the thesis. Return JSON matching RedTeamReport: "
            "crowding_risks, positioning_risks, bear_case, priced_in, red_team_summary, "
            "contrarian_view, proposed_observables. Observables must be concrete and falsifiable."
        ),
        user_prompt=thesis.model_dump_json(),
        response_model=RedTeamReport,
        mock_override=mock,
    )
    payload = result.data
    report = payload if isinstance(payload, RedTeamReport) else RedTeamReport.model_validate(payload)
    if report.thesis_slug != thesis.slug:
        report = report.model_copy(update={"thesis_slug": thesis.slug})
    report = report.model_copy(update={"execution": result.execution})
    ticker = _primary_ticker(thesis)
    filled: list[Observable] = []
    for observable in report.proposed_observables:
        if observable.rule_type == "price_rule" and not observable.ticker and ticker:
            filled.append(observable.model_copy(update={"ticker": ticker}))
        else:
            filled.append(observable)
    return report.model_copy(update={"proposed_observables": filled})
