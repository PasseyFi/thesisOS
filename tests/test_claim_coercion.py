"""Live LLM claim payloads are coerced onto the canonical InboxClaim schema."""

from __future__ import annotations

from backend.desks.analyst import coerce_claims_envelope
from backend.models import ClaimsEnvelope, SourceMeta


META = SourceMeta(
    title="Howell liquidity podcast",
    author="Michael Howell",
    source_type="podcast",
    date="2026-12-22",
    url="https://example.com/howell-liquidity",
)


def test_gemini_claim_shape_is_coerced() -> None:
    payload = {
        "claims": [
            {
                "claim": "The global liquidity cycle bottoms in Q2 2027 as AI capex drains dollar liquidity.",
                "merge_reason": None,
            },
            {
                "claim": "Real-economy credit is tightening even if headline equity indices hold.",
                "merge_reason": None,
            },
        ]
    }
    coerced = coerce_claims_envelope(payload, "transcript text", META)
    envelope = ClaimsEnvelope.model_validate(coerced)
    assert len(envelope.claims) == 2
    first = envelope.claims[0]
    assert first.source_title == META.title
    assert first.author == META.author
    assert first.source_type == "podcast"
    assert first.url == META.url
    assert "liquidity cycle" in first.core_thesis
    assert first.title
    assert first.market
    assert first.theme_tags
    assert first.relationship == "new"


def test_canonical_claim_shape_still_validates() -> None:
    payload = {
        "claims": [
            {
                "title": "Uranium term deficit",
                "core_thesis": "Reactor restarts are tightening term uranium contracting.",
                "contrarian_view": "Spot can stay loose while term tightens.",
                "tickers": [
                    {"ticker": "CCJ", "direction": "long"},
                    {"ticker": "URA", "direction": "short"},
                ],
                "timeframe": "6-12 months",
                "theme_tags": ["Uranium", "nuclear fuel"],
                "suggested_observables": ["CCJ holds above the term-price breakout"],
            }
        ]
    }
    envelope = ClaimsEnvelope.model_validate(coerce_claims_envelope(payload, "note", META))
    assert [(item.ticker, item.direction) for item in envelope.claims[0].tickers] == [
        ("CCJ", "long"),
        ("URA", "short"),
    ]
    assert envelope.claims[0].market == "Commodities"
    assert envelope.claims[0].suggested_observables[0].description == "CCJ holds above the term-price breakout"
    assert envelope.claims[0].theme_tags == ["uranium", "nuclear-fuel"]
