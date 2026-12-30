"""Write the three Phase 1 demo workspaces through the storage layer."""

from __future__ import annotations

from backend.models import ChangelogEntry, Portfolio, PortfolioAllocation, Thesis
from backend.storage import (
    append_changelog,
    ensure_layout,
    ensure_thesis_workspace,
    save_artifact_text,
    save_portfolio,
    save_source_text,
    save_thesis,
)


def _theses() -> list[Thesis]:
    rows = [
        Thesis.model_validate(
            {
                "slug": "ai-power-bottleneck",
                "title": "AI Power Bottleneck",
                "market": "AI / Utilities",
                "theme_tags": [
                    "ai-capex",
                    "power-generation",
                    "data-center-infrastructure",
                    "electrification",
                ],
                "status": "active",
                "stance": "bull",
                "timeframe": "6-18 months",
                "core_thesis": (
                    "Hyperscaler AI clusters are now power-constrained rather than GPU-constrained. "
                    "Utilities with spare interconnect capacity and electrical OEMs selling switchgear, "
                    "UPS, and liquid-cooling distribution should capture a multi-year capex cycle that "
                    "the market still treats as a one-year GPU story."
                ),
                "contrarian_view": (
                    "The bottleneck narrative is crowded. If hyperscalers pause training-cluster builds "
                    "after a digestion quarter, or if behind-the-meter gas turbines arrive faster than "
                    "expected, the scarcity premium in VRT and ETN compresses even if AI demand stays "
                    "intact. Interconnect queues can also slip, delaying revenue recognition."
                ),
                "red_team_summary": (
                    "Crowding in liquid-cooling and electrical names is elevated. The tape already "
                    "prices a multi-year backlog. A single hyperscaler capex guide-down would hit the "
                    "group together. Invalidation is price-and-crowding based, not a vague AI-winter story."
                ),
                "risk_pm_notes": (
                    "Thesis is 24% of the book across VRT, CEG, and ETN. Combined with any future "
                    "semiconductor exposure this concentrates the book on AI capex. Cash should stay "
                    "above 25% until the weakening capex observable is resolved."
                ),
                "positions": [
                    {
                        "ticker": "VRT",
                        "direction": "long",
                        "size_pct": 10.0,
                        "role": "primary — data-center power and cooling",
                        "entry_price": 118.0,
                        "invalidation_price": 96.0,
                    },
                    {
                        "ticker": "CEG",
                        "direction": "long",
                        "size_pct": 8.0,
                        "role": "nuclear generation with hyperscaler PPAs",
                        "entry_price": 275.0,
                        "invalidation_price": 230.0,
                    },
                    {
                        "ticker": "ETN",
                        "direction": "long",
                        "size_pct": 6.0,
                        "role": "electrical equipment and switchgear",
                        "entry_price": 335.0,
                        "invalidation_price": 290.0,
                    },
                ],
                "observables": [
                    {
                        "id": "ai-power-entry-vrt",
                        "kind": "entry",
                        "description": "VRT holds above the $110 breakout for 5 sessions, confirming the power-bottleneck bid.",
                        "rule_type": "price_rule",
                        "ticker": "VRT",
                        "operator": "gt",
                        "threshold": 110.0,
                        "days": 5,
                        "status": "triggered",
                        "evidence": "Entry rule previously satisfied; the position is live.",
                        "last_checked": "2026-12-18",
                    },
                    {
                        "id": "ai-power-invalidation-crowding",
                        "kind": "invalidation",
                        "description": "VRT closes below $96 for 3 consecutive sessions — crowding unwind and thesis invalidation.",
                        "rule_type": "price_rule",
                        "ticker": "VRT",
                        "operator": "lt",
                        "threshold": 96.0,
                        "days": 3,
                        "status": "broken",
                        "evidence": "VRT closed below $96 for 3 consecutive sessions as of 2026-12-18. Crowding-unwind invalidation is broken.",
                        "last_checked": "2026-12-18",
                    },
                    {
                        "id": "ai-power-capex-guide",
                        "kind": "confirmation",
                        "description": "Top-4 hyperscaler aggregate capex guidance remains in expansion versus the prior quarter.",
                        "rule_type": "qualitative",
                        "ticker": None,
                        "operator": None,
                        "threshold": None,
                        "days": 1,
                        "status": "weakening",
                        "evidence": "Latest ingested letter notes one hyperscaler flattening 2027 capex commentary while others remain in expansion. Confirmation is weakening, not yet broken.",
                        "last_checked": "2026-12-18",
                    },
                ],
                "sources": [
                    {
                        "id": "src-ai-power-lattice-letter",
                        "title": "The Interconnect Is the New GPU",
                        "author": "Lattice Infrastructure Partners",
                        "source_type": "letter",
                        "date": "2026-11-04",
                        "stance": "supports",
                        "summary": "Argues cluster delivery is gated by substations, switchgear, and liquid-cooling distribution, with VRT and ETN as the scarce equipment sleeve.",
                    },
                    {
                        "id": "src-ai-power-grid-podcast",
                        "title": "Power After the GPU Shortage",
                        "author": "Helios Macro Podcast",
                        "source_type": "podcast",
                        "date": "2026-12-09",
                        "stance": "refines",
                        "summary": "Adds CEG as the generation expression via hyperscaler PPAs and flags crowding in cooling names after the autumn melt-up.",
                    },
                    {
                        "id": "src-ai-power-capex-note",
                        "title": "Hyperscaler Capex Digest — December",
                        "author": "Northline Research",
                        "source_type": "research",
                        "date": "2026-12-16",
                        "stance": "challenges",
                        "summary": "One top-4 buyer flattened 2027 capex language. Aggregate spend is still up, but the confirmation observable is no longer clean.",
                    },
                ],
                "created_at": "2026-10-21T14:00:00Z",
                "updated_at": "2026-12-18T21:10:00Z",
                "close_note": None,
            }
        ),
        Thesis.model_validate(
            {
                "slug": "copper-structural-deficit",
                "title": "Copper Structural Deficit",
                "market": "Commodities",
                "theme_tags": ["copper", "electrification", "mine-supply", "china-grid"],
                "status": "active",
                "stance": "bull",
                "timeframe": "12-24 months",
                "core_thesis": (
                    "Visible copper mine supply cannot meet grid, EV, and data-center demand through "
                    "the late 2020s without a sustained price that funds new projects. Concentrate "
                    "tightness and a thin project pipeline keep the deficit structural rather than cyclical."
                ),
                "contrarian_view": (
                    "A China property or grid-spend disappointment can swamp the deficit math for "
                    "several quarters. Scrap supply is price-elastic, and a stronger dollar plus "
                    "inventory rebuild on the LME can reprice FCX even if the long-run balance stays tight."
                ),
                "red_team_summary": (
                    "The deficit is well advertised. Positioning in copper miners is no longer cheap. "
                    "The thesis fails if treatment charges collapse because demand, not mine supply, "
                    "is the binding constraint, or if FCX breaks the invalidation level on a China scare."
                ),
                "risk_pm_notes": (
                    "20% of the book in FCX and COPX. Overlap with the AI power thesis is moderate "
                    "via electrification, but the factor is commodities beta rather than US duration. "
                    "Keep the sleeve intact while observables hold."
                ),
                "positions": [
                    {
                        "ticker": "FCX",
                        "direction": "long",
                        "size_pct": 12.0,
                        "role": "primary — large-cap copper producer",
                        "entry_price": 42.5,
                        "invalidation_price": 34.0,
                    },
                    {
                        "ticker": "COPX",
                        "direction": "long",
                        "size_pct": 8.0,
                        "role": "miners basket for beta to the deficit",
                        "entry_price": 48.0,
                        "invalidation_price": 38.0,
                    },
                ],
                "observables": [
                    {
                        "id": "copper-entry-fcx",
                        "kind": "entry",
                        "description": "FCX holds above $40 for 5 sessions after the concentrate-tightness breakout.",
                        "rule_type": "price_rule",
                        "ticker": "FCX",
                        "operator": "gt",
                        "threshold": 40.0,
                        "days": 5,
                        "status": "triggered",
                        "evidence": "Entry rule previously satisfied; the position is live.",
                        "last_checked": "2026-12-18",
                    },
                    {
                        "id": "copper-invalidation-fcx",
                        "kind": "invalidation",
                        "description": "FCX closes below $34 for 3 consecutive sessions.",
                        "rule_type": "price_rule",
                        "ticker": "FCX",
                        "operator": "lt",
                        "threshold": 34.0,
                        "days": 3,
                        "status": "holding",
                        "evidence": "FCX remains above the $34 invalidation. Last check found no 3-session break.",
                        "last_checked": "2026-12-18",
                    },
                    {
                        "id": "copper-tc-confirmation",
                        "kind": "confirmation",
                        "description": "Spot copper treatment charges remain depressed, confirming concentrate tightness.",
                        "rule_type": "qualitative",
                        "ticker": None,
                        "operator": None,
                        "threshold": None,
                        "days": 1,
                        "status": "holding",
                        "evidence": "Latest research note still describes historically low spot TCs and delayed mine ramp commentary.",
                        "last_checked": "2026-12-18",
                    },
                ],
                "sources": [
                    {
                        "id": "src-copper-andes-letter",
                        "title": "Why the Copper Deficit Survived the Slowdown",
                        "author": "Andes Resource Partners",
                        "source_type": "letter",
                        "date": "2026-09-18",
                        "stance": "supports",
                        "summary": "Documents a thin 2027-2029 project pipeline and argues grid plus data-center demand keeps the market in deficit even with softer China property.",
                    },
                    {
                        "id": "src-copper-tc-research",
                        "title": "Concentrate TCs and Scrap Elasticity",
                        "author": "Northline Research",
                        "source_type": "research",
                        "date": "2026-12-02",
                        "stance": "supports",
                        "summary": "Spot treatment charges remain depressed. Scrap is responding, but not enough to refill smelter feed without higher prices.",
                    },
                ],
                "created_at": "2026-09-22T13:30:00Z",
                "updated_at": "2026-12-18T21:10:00Z",
                "close_note": None,
            }
        ),
        Thesis.model_validate(
            {
                "slug": "us-curve-steepener",
                "title": "US Curve Steepener",
                "market": "US Rates",
                "theme_tags": ["us-rates", "curve-steepener", "duration", "fiscal-supply"],
                "status": "active",
                "stance": "relative_value",
                "timeframe": "6-12 months",
                "core_thesis": (
                    "The US curve is still too flat relative to sticky term premium, coupon supply, "
                    "and a Fed that can ease the front end without pinning the long end. Long TBT "
                    "against a long SHY ballast expresses a 2s30s steepener without a naked duration short."
                ),
                "contrarian_view": (
                    "A growth scare or equity drawdown can bull-flatten the curve violently as the "
                    "long end rallies harder than the front end. Fiscal headlines can also reverse if "
                    "issuance is absorbed by pensions. TBT's daily reset makes a slow grind expensive."
                ),
                "red_team_summary": (
                    "Steepeners are a consensus macro trade after every hiking cycle. The expression "
                    "fails if recession pricing returns and 30-year yields collapse, or if TBT bleeds "
                    "through a range-bound long end. Invalidation is a sustained TBT break, not a one-day spike."
                ),
                "risk_pm_notes": (
                    "24% of the book in TBT and SHY. This is the book's rates sleeve and offsets some "
                    "equity beta from the AI and copper theses. Do not add equity gross without "
                    "checking that cash remains above 25%."
                ),
                "positions": [
                    {
                        "ticker": "TBT",
                        "direction": "long",
                        "size_pct": 14.0,
                        "role": "primary — inverse long-duration expression of higher long yields",
                        "entry_price": 33.0,
                        "invalidation_price": 27.5,
                    },
                    {
                        "ticker": "SHY",
                        "direction": "long",
                        "size_pct": 10.0,
                        "role": "front-end ballast if the Fed eases while term premium rebuilds",
                        "entry_price": 82.4,
                        "invalidation_price": 80.8,
                    },
                ],
                "observables": [
                    {
                        "id": "steepener-entry-tbt",
                        "kind": "entry",
                        "description": "TBT holds above $31 for 5 sessions, confirming long-end cheapening.",
                        "rule_type": "price_rule",
                        "ticker": "TBT",
                        "operator": "gt",
                        "threshold": 31.0,
                        "days": 5,
                        "status": "triggered",
                        "evidence": "Entry rule previously satisfied; the position is live.",
                        "last_checked": "2026-12-18",
                    },
                    {
                        "id": "steepener-invalidation-tbt",
                        "kind": "invalidation",
                        "description": "TBT closes below $27.50 for 3 consecutive sessions — bull-flatten invalidation.",
                        "rule_type": "price_rule",
                        "ticker": "TBT",
                        "operator": "lt",
                        "threshold": 27.5,
                        "days": 3,
                        "status": "holding",
                        "evidence": "TBT remains above the $27.50 invalidation. Last check found no 3-session break.",
                        "last_checked": "2026-12-18",
                    },
                    {
                        "id": "steepener-supply-confirmation",
                        "kind": "confirmation",
                        "description": "Treasury coupon supply and term-premium commentary remain consistent with a steeper curve.",
                        "rule_type": "qualitative",
                        "ticker": None,
                        "operator": None,
                        "threshold": None,
                        "days": 1,
                        "status": "holding",
                        "evidence": "Latest rates letter still flags heavy coupon supply and a rebuilding term premium. No growth-scare flatten has appeared in ingested sources.",
                        "last_checked": "2026-12-18",
                    },
                ],
                "sources": [
                    {
                        "id": "src-steepener-rates-letter",
                        "title": "Term Premium After the Easing Cycle",
                        "author": "Harbor Rates Letter",
                        "source_type": "letter",
                        "date": "2026-10-30",
                        "stance": "supports",
                        "summary": "Argues the long end still underprices coupon supply and fiscal duration, so 2s30s can steepen even if the Fed cuts the front end.",
                    },
                    {
                        "id": "src-steepener-podcast",
                        "title": "Why Steepeners Fail in a Growth Scare",
                        "author": "Macro Desk Podcast",
                        "source_type": "podcast",
                        "date": "2026-11-21",
                        "stance": "challenges",
                        "summary": "Walks through bull-flatten episodes and TBT path dependency. The thesis kept the invalidation at a 3-session TBT break rather than a discretionary macro call.",
                    },
                ],
                "created_at": "2026-11-03T15:00:00Z",
                "updated_at": "2026-12-18T21:10:00Z",
                "close_note": None,
            }
        ),
    ]
    return [thesis.model_copy(update={"visibility": "public"}) for thesis in rows]


def _changelog_for(slug: str) -> list[ChangelogEntry]:
    common_open = {
        "ai-power-bottleneck": [
            ChangelogEntry(
                ts="2026-10-21T14:00:00Z",
                actor="cio",
                action="thesis_opened",
                summary="Opened AI Power Bottleneck as a candidate after the Lattice letter.",
            ),
            ChangelogEntry(
                ts="2026-10-28T16:20:00Z",
                actor="red_team",
                action="red_team_run",
                summary="Red Team locked crowding and a VRT price invalidation as the exit trigger.",
            ),
            ChangelogEntry(
                ts="2026-11-05T13:05:00Z",
                actor="cio",
                action="sized_position",
                summary="CIO approved a 24% sleeve across VRT, CEG, and ETN.",
            ),
            ChangelogEntry(
                ts="2026-12-18T21:10:00Z",
                actor="watchtower",
                action="invalidation_broken",
                summary="Observables agent marked the VRT crowding invalidation broken and the capex confirmation weakening.",
            ),
        ],
        "copper-structural-deficit": [
            ChangelogEntry(
                ts="2026-09-22T13:30:00Z",
                actor="cio",
                action="thesis_opened",
                summary="Opened Copper Structural Deficit from the Andes Resource letter.",
            ),
            ChangelogEntry(
                ts="2026-09-29T17:00:00Z",
                actor="risk_pm",
                action="risk_check",
                summary="Risk/PM cleared a 20% sleeve in FCX and COPX with moderate electrification overlap.",
            ),
            ChangelogEntry(
                ts="2026-10-06T14:40:00Z",
                actor="cio",
                action="sized_position",
                summary="CIO sized FCX at 12% and COPX at 8%.",
            ),
            ChangelogEntry(
                ts="2026-12-18T21:10:00Z",
                actor="watchtower",
                action="watchtower_run",
                summary="Observables agent reported all copper observables holding.",
            ),
        ],
        "us-curve-steepener": [
            ChangelogEntry(
                ts="2026-11-03T15:00:00Z",
                actor="cio",
                action="thesis_opened",
                summary="Opened US Curve Steepener as a relative-value rates sleeve.",
            ),
            ChangelogEntry(
                ts="2026-11-10T18:15:00Z",
                actor="red_team",
                action="red_team_run",
                summary="Red Team required a 3-session TBT break as invalidation because of bull-flatten risk.",
            ),
            ChangelogEntry(
                ts="2026-11-12T14:00:00Z",
                actor="cio",
                action="sized_position",
                summary="CIO sized TBT at 14% and SHY at 10%.",
            ),
            ChangelogEntry(
                ts="2026-12-18T21:10:00Z",
                actor="watchtower",
                action="watchtower_run",
                summary="Observables agent reported all steepener observables holding.",
            ),
        ],
    }
    return common_open[slug]


def _sources_for(slug: str) -> dict[str, str]:
    bodies = {
        "ai-power-bottleneck": {
            "src-ai-power-lattice-letter.txt": (
                "Lattice Infrastructure Partners — The Interconnect Is the New GPU\n"
                "4 November 2026\n\n"
                "Cluster delivery is gated by substations, switchgear, and liquid-cooling "
                "distribution. VRT and ETN remain the scarce equipment sleeve.\n"
            ),
            "src-ai-power-grid-podcast.txt": (
                "Helios Macro Podcast — Power After the GPU Shortage\n"
                "9 December 2026\n\n"
                "Adds CEG as the generation expression via hyperscaler PPAs and flags "
                "crowding in cooling names after the autumn melt-up.\n"
            ),
            "src-ai-power-capex-note.txt": (
                "Northline Research — Hyperscaler Capex Digest, December 2026\n\n"
                "One top-4 buyer flattened 2027 capex language. Aggregate spend is still up, "
                "but the confirmation observable is no longer clean.\n"
            ),
        },
        "copper-structural-deficit": {
            "src-copper-andes-letter.txt": (
                "Andes Resource Partners — Why the Copper Deficit Survived the Slowdown\n"
                "18 September 2026\n\n"
                "The 2027-2029 project pipeline is thin. Grid and data-center demand keep "
                "the market in deficit even with softer China property.\n"
            ),
            "src-copper-tc-research.txt": (
                "Northline Research — Concentrate TCs and Scrap Elasticity\n"
                "2 December 2026\n\n"
                "Spot treatment charges remain depressed. Scrap is responding, but not "
                "enough to refill smelter feed without higher prices.\n"
            ),
        },
        "us-curve-steepener": {
            "src-steepener-rates-letter.txt": (
                "Harbor Rates Letter — Term Premium After the Easing Cycle\n"
                "30 October 2026\n\n"
                "The long end still underprices coupon supply and fiscal duration. 2s30s "
                "can steepen even if the Fed cuts the front end.\n"
            ),
            "src-steepener-podcast.txt": (
                "Macro Desk Podcast — Why Steepeners Fail in a Growth Scare\n"
                "21 November 2026\n\n"
                "Bull-flatten episodes and TBT path dependency. Invalidation stays a "
                "3-session TBT break rather than a discretionary macro call.\n"
            ),
        },
    }
    return bodies[slug]


def seed() -> None:
    ensure_layout()
    for thesis in _theses():
        ensure_thesis_workspace(thesis.slug)
        save_thesis(thesis)
        for entry in _changelog_for(thesis.slug):
            append_changelog(thesis.slug, entry)
        for filename, content in _sources_for(thesis.slug).items():
            save_source_text(thesis.slug, filename, content)
        save_artifact_text(
            thesis.slug,
            "README.txt",
            f"Artifacts for {thesis.slug} are written here by desks after CIO-approved runs.\n",
        )

    save_portfolio(
        Portfolio(
            cash_pct=32.0,
            allocations=[
                PortfolioAllocation(thesis_slug="ai-power-bottleneck", size_pct=24.0),
                PortfolioAllocation(thesis_slug="copper-structural-deficit", size_pct=20.0),
                PortfolioAllocation(thesis_slug="us-curve-steepener", size_pct=24.0),
            ],
            nav=100_000.0,
            updated_at="2026-12-18T21:10:00Z",
        )
    )


if __name__ == "__main__":
    seed()
