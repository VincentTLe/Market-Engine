from __future__ import annotations

import re
from datetime import UTC, datetime

from app.ingest.polymarket.types import TrackedMarket
from app.ingest.types import EvidenceCandidate

WORD_PATTERN = re.compile(r"[a-z0-9][a-z0-9\-$]{1,}")
STOPWORDS = frozenset(
    {
        "about",
        "after",
        "against",
        "before",
        "below",
        "come",
        "could",
        "from",
        "have",
        "into",
        "month",
        "next",
        "over",
        "this",
        "what",
        "when",
        "will",
        "with",
        "would",
        "year",
    }
)
FAMILY_HINTS: dict[str, set[str]] = {
    "us_macro": {
        "cpi",
        "inflation",
        "fed",
        "fomc",
        "rates",
        "rate",
        "payrolls",
        "jobs",
        "employment",
        "unemployment",
    },
    "crypto": {
        "bitcoin",
        "btc",
        "ethereum",
        "eth",
        "crypto",
        "etf",
        "solana",
        "sol",
    },
    "ai_megacap": {
        "ai",
        "openai",
        "anthropic",
        "nvidia",
        "microsoft",
        "google",
        "alphabet",
        "meta",
        "apple",
        "amazon",
        "tesla",
    },
}


def extract_keywords(text: str) -> set[str]:
    lowered = text.lower()
    return {
        token
        for token in WORD_PATTERN.findall(lowered)
        if token not in STOPWORDS and len(token) >= 3
    }


def _market_keywords(market: TrackedMarket) -> set[str]:
    return extract_keywords(f"{market.question} {market.slug or ''}")


def _market_family_keywords(market: TrackedMarket) -> set[str]:
    return FAMILY_HINTS.get(market.market_family, set())


def _candidate_keywords(candidate: EvidenceCandidate) -> set[str]:
    text_keywords = extract_keywords(
        " ".join(part for part in [candidate.title, candidate.summary or ""] if part)
    )
    return text_keywords | set(candidate.keywords)


def score_candidate_for_market(candidate: EvidenceCandidate, market: TrackedMarket) -> int:
    if candidate.market_families and market.market_family not in candidate.market_families:
        return 0

    candidate_keywords = _candidate_keywords(candidate)
    direct_overlap = _market_keywords(market) & candidate_keywords
    family_overlap = _market_family_keywords(market) & candidate_keywords
    score = (len(direct_overlap) * 3) + len(family_overlap)

    slug_phrase = (market.slug or "").replace("-", " ").strip().lower()
    headline = f"{candidate.title} {candidate.summary or ''}".lower()
    if slug_phrase and slug_phrase in headline:
        score += 3
    if market.question.lower() in headline:
        score += 5
    return score


def rank_candidates_for_market(
    candidates: list[EvidenceCandidate],
    *,
    market: TrackedMarket,
    limit: int,
) -> list[EvidenceCandidate]:
    now = datetime.now(UTC)
    scored: list[tuple[int, float, float, EvidenceCandidate]] = []
    for candidate in candidates:
        score = score_candidate_for_market(candidate, market)
        if score <= 0:
            continue
        published_at = candidate.published_at or now
        scored.append((score, candidate.authority_score, published_at.timestamp(), candidate))

    scored.sort(key=lambda item: (item[0], item[1], item[2]), reverse=True)
    return [candidate for *_meta, candidate in scored[:limit]]
