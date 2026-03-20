"""RSS ingestion package."""

from app.ingest.rss.client import RssFeedClient, parse_feed
from app.ingest.rss.normalize import normalize_rss_entry
from app.ingest.rss.sources import RSS_SOURCE_REGISTRY, sources_for_market_families
from app.ingest.rss.types import RssFeedEntry, RssSourceDefinition

__all__ = [
    "RSS_SOURCE_REGISTRY",
    "RssFeedClient",
    "RssFeedEntry",
    "RssSourceDefinition",
    "normalize_rss_entry",
    "parse_feed",
    "sources_for_market_families",
]
