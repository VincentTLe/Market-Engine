from __future__ import annotations

import math
from datetime import UTC, datetime

from app.world_state.types import EvidenceItem


def score_evidence_item(
    item: EvidenceItem,
    *,
    decay_hours: int,
    reference_time: datetime | None = None,
) -> float:
    reference = reference_time or datetime.now(UTC)
    if item.published_at is None:
        recency_score = 0.5
    else:
        published_at = item.published_at
        if published_at.tzinfo is None:
            published_at = published_at.replace(tzinfo=UTC)
        age_seconds = max(0.0, (reference - published_at).total_seconds())
        age_hours = age_seconds / 3600
        recency_score = math.exp(-age_hours / max(decay_hours, 1))
    return round((item.authority_score * 0.65) + (recency_score * 0.35), 4)


def rank_evidence(
    evidence_items: list[EvidenceItem],
    *,
    decay_hours: int,
    reference_time: datetime | None = None,
) -> list[EvidenceItem]:
    return sorted(
        evidence_items,
        key=lambda item: score_evidence_item(
            item,
            decay_hours=decay_hours,
            reference_time=reference_time,
        ),
        reverse=True,
    )
