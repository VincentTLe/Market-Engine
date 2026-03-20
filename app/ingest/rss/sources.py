from __future__ import annotations

from app.ingest.crypto.sources import CRYPTO_SOURCE_REGISTRY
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
    "openai_news": RssSourceDefinition(
        key="openai_news",
        feed_url="https://openai.com/news/rss.xml",
        authority_score=0.95,
        market_families=["ai_megacap"],
        default_keywords=["openai", "chatgpt", "gpt", "api", "research", "model"],
        publisher="OpenAI",
    ),
    "nvidia_newsroom": RssSourceDefinition(
        key="nvidia_newsroom",
        feed_url="https://nvidianews.nvidia.com/rss.xml",
        authority_score=0.94,
        market_families=["ai_megacap"],
        default_keywords=["nvidia", "gpu", "blackwell", "cuda", "datacenter", "ai"],
        publisher="NVIDIA Newsroom",
    ),
    "nvidia_developer_blog": RssSourceDefinition(
        key="nvidia_developer_blog",
        feed_url="https://developer.nvidia.com/blog/feed/",
        authority_score=0.9,
        market_families=["ai_megacap"],
        default_keywords=["nvidia", "cuda", "gpu", "inference", "training", "ai"],
        publisher="NVIDIA Developer Blog",
    ),
}


def sources_for_market_families(families: set[str]) -> list[RssSourceDefinition]:
    registry = {**CRYPTO_SOURCE_REGISTRY, **RSS_SOURCE_REGISTRY}
    matched_sources = [
        source
        for source in registry.values()
        if not source.market_families or bool(families & set(source.market_families))
    ]
    return matched_sources or list(registry.values())
