from __future__ import annotations

import asyncio
from collections.abc import Sequence
from typing import Protocol

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import init_db, session_scope
from app.ingest.evidence_store import upsert_evidence_candidates
from app.ingest.macro import FredClient
from app.ingest.polymarket.store import load_tracked_markets
from app.ingest.polymarket.types import MarketFamilyName
from app.ingest.rss import (
    RssFeedClient,
    RssFeedEntry,
    RssSourceDefinition,
    normalize_rss_entry,
    sources_for_market_families,
)
from app.ingest.types import EvidenceCandidate
from app.world_state.semantic import SemanticEvidenceIndex
from app.world_state.types import EvidenceItem

DEFAULT_FEED_ITEMS_PER_SOURCE = 10
TARGET_MARKET_FAMILIES: tuple[MarketFamilyName, ...] = ("us_macro", "crypto", "ai_megacap")


class SupportsRssFetch(Protocol):
    async def fetch_entries(
        self,
        source: RssSourceDefinition,
        *,
        limit: int,
    ) -> list[RssFeedEntry]: ...


class SupportsEvidenceSemanticIndex(Protocol):
    def upsert(self, items: Sequence[EvidenceItem]) -> None: ...


def _dedupe_candidates(candidates: list[EvidenceCandidate]) -> list[EvidenceCandidate]:
    deduped: dict[str, EvidenceCandidate] = {}
    for candidate in candidates:
        existing = deduped.get(candidate.url)
        if existing is None:
            deduped[candidate.url] = candidate
            continue

        existing_timestamp = existing.published_at.timestamp() if existing.published_at else 0.0
        candidate_timestamp = candidate.published_at.timestamp() if candidate.published_at else 0.0
        if candidate_timestamp >= existing_timestamp:
            deduped[candidate.url] = candidate
    return list(deduped.values())


async def _fetch_rss_candidates(
    *,
    client: SupportsRssFetch,
    tracked_families: set[str],
    limit_per_source: int,
) -> list[EvidenceCandidate]:
    logger = get_logger(job="fetch_evidence", source="rss")
    sources = sources_for_market_families(tracked_families)
    if not sources:
        return []

    feed_results = await asyncio.gather(
        *(client.fetch_entries(source, limit=limit_per_source) for source in sources),
        return_exceptions=True,
    )
    candidates: list[EvidenceCandidate] = []
    for source, entries in zip(sources, feed_results, strict=True):
        if isinstance(entries, Exception):
            logger.warning(
                "rss_source_failed",
                source_key=source.key,
                publisher=source.publisher,
                error=str(entries),
            )
            continue
        if not isinstance(entries, list):
            logger.warning(
                "rss_source_failed",
                source_key=source.key,
                publisher=source.publisher,
                error=f"unexpected result type: {type(entries).__name__}",
            )
            continue
        candidates.extend(normalize_rss_entry(entry, source=source) for entry in entries)
    return candidates


async def fetch_and_store_evidence(
    *,
    rss_client: SupportsRssFetch,
    fred_client: FredClient | None,
    semantic_index: SupportsEvidenceSemanticIndex,
    limit_per_source: int = DEFAULT_FEED_ITEMS_PER_SOURCE,
    tracked_market_limit: int | None = None,
) -> tuple[int, int, int, int]:
    settings = get_settings()
    market_limit = tracked_market_limit or settings.max_tracked_markets
    async with session_scope() as session:
        tracked_markets = await load_tracked_markets(
            session,
            limit=market_limit,
            market_families=TARGET_MARKET_FAMILIES,
        )

    tracked_families = {str(market.market_family) for market in tracked_markets}
    rss_candidates = await _fetch_rss_candidates(
        client=rss_client,
        tracked_families=tracked_families,
        limit_per_source=limit_per_source,
    )

    fred_candidates: list[EvidenceCandidate] = []
    if fred_client is not None and "us_macro" in tracked_families and fred_client.available():
        fred_candidates = await fred_client.fetch_candidates()

    candidates = _dedupe_candidates(rss_candidates + fred_candidates)
    if not candidates:
        return len(tracked_markets), 0, 0, 0

    semantic_index.upsert([candidate.as_evidence_item() for candidate in candidates])
    async with session_scope() as session:
        stored_count = await upsert_evidence_candidates(session, candidates)

    return len(tracked_markets), len(rss_candidates), len(fred_candidates), stored_count


async def main() -> None:
    settings = get_settings()
    logger = get_logger(job="fetch_evidence", source="evidence")
    semantic_index = SemanticEvidenceIndex()
    await init_db()

    async with RssFeedClient() as rss_client:
        if settings.fred_api_key:
            async with FredClient(settings=settings) as fred_client:
                tracked_count, rss_count, fred_count, stored_count = (
                    await fetch_and_store_evidence(
                        rss_client=rss_client,
                        fred_client=fred_client,
                        semantic_index=semantic_index,
                        tracked_market_limit=settings.max_tracked_markets,
                    )
                )
        else:
            tracked_count, rss_count, fred_count, stored_count = await fetch_and_store_evidence(
                rss_client=rss_client,
                fred_client=None,
                semantic_index=semantic_index,
                tracked_market_limit=settings.max_tracked_markets,
            )

    logger.info(
        "evidence_fetched",
        tracked_market_count=tracked_count,
        rss_candidate_count=rss_count,
        fred_candidate_count=fred_count,
        stored_count=stored_count,
    )


if __name__ == "__main__":
    asyncio.run(main())
