from __future__ import annotations

from collections.abc import Sequence
from typing import Any, cast

from sqlalchemy import Select, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EvidenceRecord
from app.ingest.matching import rank_candidates_for_market
from app.ingest.polymarket.types import TrackedMarket
from app.ingest.types import EvidenceCandidate
from app.world_state.types import EvidenceItem

# Relevance is market-specific, so retrieval starts from a wider recent pool and
# narrows only after matching against the market question.
DEFAULT_RETRIEVAL_BUFFER_MULTIPLIER = 6


def _build_source_metadata(candidate: EvidenceCandidate) -> dict[str, Any]:
    metadata = dict(candidate.source_metadata)
    metadata["market_families"] = list(candidate.market_families)
    metadata["keywords"] = list(candidate.keywords)
    return metadata


def _record_to_candidate(record: EvidenceRecord) -> EvidenceCandidate:
    metadata: dict[str, Any] = record.source_metadata or {}
    market_families = cast(list[str], metadata.get("market_families", []))
    keywords = cast(list[str], metadata.get("keywords", []))
    source_metadata = {
        key: value
        for key, value in metadata.items()
        if key not in {"market_families", "keywords"}
    }

    return EvidenceCandidate(
        candidate_id=record.embedding_id or f"evidence-{record.id}",
        source=record.source,
        title=record.title,
        url=record.url,
        summary=record.summary,
        content=record.content,
        published_at=record.published_at,
        authority_score=record.authority_score,
        market_families=market_families,
        keywords=keywords,
        source_metadata=source_metadata,
    )


async def upsert_evidence_candidates(
    session: AsyncSession,
    candidates: Sequence[EvidenceCandidate],
) -> int:
    stored_count = 0
    for candidate in candidates:
        statement: Select[tuple[EvidenceRecord]] = select(EvidenceRecord).where(
            EvidenceRecord.url == candidate.url
        )
        existing = await session.scalar(statement)
        metadata = _build_source_metadata(candidate)
        if existing is None:
            session.add(
                EvidenceRecord(
                    market_id=None,
                    source=candidate.source,
                    title=candidate.title,
                    url=candidate.url,
                    published_at=candidate.published_at,
                    summary=candidate.summary,
                    content=candidate.content,
                    authority_score=candidate.authority_score,
                    embedding_id=candidate.candidate_id,
                    source_metadata=metadata,
                )
            )
        else:
            existing.source = candidate.source
            existing.title = candidate.title
            existing.published_at = candidate.published_at
            existing.summary = candidate.summary
            existing.content = candidate.content
            existing.authority_score = candidate.authority_score
            existing.embedding_id = candidate.candidate_id
            existing.source_metadata = metadata
        stored_count += 1
    return stored_count


async def load_relevant_evidence(
    session: AsyncSession,
    *,
    market: TrackedMarket,
    limit: int = 12,
) -> list[EvidenceItem]:
    statement: Select[tuple[EvidenceRecord]] = (
        select(EvidenceRecord)
        .where(or_(EvidenceRecord.market_id.is_(None), EvidenceRecord.market_id == market.id))
        .order_by(EvidenceRecord.published_at.desc(), EvidenceRecord.created_at.desc())
        .limit(limit * DEFAULT_RETRIEVAL_BUFFER_MULTIPLIER)
    )
    records = (await session.execute(statement)).scalars().all()
    candidates = [_record_to_candidate(record) for record in records]
    ranked = rank_candidates_for_market(candidates, market=market, limit=limit)
    return [candidate.as_evidence_item() for candidate in ranked]
