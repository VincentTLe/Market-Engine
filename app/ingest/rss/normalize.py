from __future__ import annotations

import hashlib

from app.ingest.rss.types import RssFeedEntry, RssSourceDefinition
from app.ingest.types import EvidenceCandidate


def normalize_rss_entry(
    entry: RssFeedEntry,
    *,
    source: RssSourceDefinition,
) -> EvidenceCandidate:
    stable_key = hashlib.sha1(
        f"{source.key}:{entry.url}".encode(),
        usedforsecurity=False,
    ).hexdigest()[:16]
    return EvidenceCandidate(
        candidate_id=f"{source.key}:{stable_key}",
        source=source.key,
        title=entry.title,
        url=entry.url,
        summary=entry.summary,
        content=entry.content,
        published_at=entry.published_at,
        authority_score=source.authority_score,
        market_families=list(source.market_families),
        keywords=list(source.default_keywords),
        source_metadata={
            "entry_id": entry.entry_id,
            "publisher": source.publisher,
            "feed_url": source.feed_url,
        },
    )
