from __future__ import annotations

from app.ingest.rss.types import RssSourceDefinition

RSS_SOURCE_REGISTRY: dict[str, RssSourceDefinition] = {
    "fed_press_releases": RssSourceDefinition(
        key="fed_press_releases",
        feed_url="https://www.federalreserve.gov/feeds/press_all.xml",
        authority_score=0.96,
        market_families=["us_macro"],
        default_keywords=["fed", "fomc", "rates", "policy", "inflation", "economy"],
        publisher="Federal Reserve",
    ),
    "bls_cpi": RssSourceDefinition(
        key="bls_cpi",
        feed_url="https://www.bls.gov/feed/cpi.rss",
        authority_score=0.95,
        market_families=["us_macro"],
        default_keywords=["cpi", "inflation", "consumer price", "prices"],
        publisher="Bureau of Labor Statistics",
    ),
    "bls_employment": RssSourceDefinition(
        key="bls_employment",
        feed_url="https://www.bls.gov/feed/empsit.rss",
        authority_score=0.95,
        market_families=["us_macro"],
        default_keywords=["jobs", "employment", "payrolls", "labor", "unemployment"],
        publisher="Bureau of Labor Statistics",
    ),
}


def sources_for_market_families(families: set[str]) -> list[RssSourceDefinition]:
    matched_sources = [
        source
        for source in RSS_SOURCE_REGISTRY.values()
        if not source.market_families or bool(families & set(source.market_families))
    ]
    return matched_sources or list(RSS_SOURCE_REGISTRY.values())
