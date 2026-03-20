from __future__ import annotations

import re
from collections import Counter
from typing import Literal

from app.world_state.types import Claim, Entity, EvidenceItem

ENTITY_PATTERN = re.compile(r"\b(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2}|[A-Z]{2,5})\b")
SENTENCE_PATTERN = re.compile(r"(?<=[.!?])\s+")
STOPWORDS = {"A", "An", "And", "The", "This", "That", "Those", "These", "For", "With"}
NEGATIVE_CUES = {"delay", "drop", "fall", "loss", "miss", "risk", "slow", "weak"}
POSITIVE_CUES = {"approve", "beat", "gain", "launch", "rise", "strong", "surge", "win"}


def _guess_entity_type(name: str) -> str:
    if name.isupper() and len(name) <= 5:
        return "ticker"
    if "Fed" in name or "SEC" in name:
        return "institution"
    return "organization"


def extract_entities(evidence_items: list[EvidenceItem], *, limit: int = 10) -> list[Entity]:
    counts: Counter[str] = Counter()
    for item in evidence_items:
        text = " ".join(part for part in [item.title, item.summary, item.content] if part)
        for match in ENTITY_PATTERN.findall(text):
            candidate = match.strip()
            if candidate in STOPWORDS or len(candidate) < 2:
                continue
            counts[candidate] += 1

    return [
        Entity(name=name, entity_type=_guess_entity_type(name))
        for name, _count in counts.most_common(limit)
    ]


def extract_claims(evidence_items: list[EvidenceItem], *, limit: int = 12) -> list[Claim]:
    claims: list[Claim] = []
    for item in evidence_items[:limit]:
        source_text = item.summary or item.content or item.title
        first_sentence = SENTENCE_PATTERN.split(source_text.strip())[0]
        lowered = first_sentence.lower()
        if any(token in lowered for token in POSITIVE_CUES):
            polarity: Literal["support", "oppose", "neutral"] = "support"
        elif any(token in lowered for token in NEGATIVE_CUES):
            polarity = "oppose"
        else:
            polarity = "neutral"
        claims.append(
            Claim(
                claim_id=item.evidence_id,
                text=first_sentence,
                polarity=polarity,
                confidence=round(max(0.2, item.authority_score), 3),
                evidence_ids=[item.evidence_id],
            )
        )
    return claims
