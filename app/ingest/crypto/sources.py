from __future__ import annotations

from app.ingest.rss.types import RssSourceDefinition

CRYPTO_SOURCE_REGISTRY: dict[str, RssSourceDefinition] = {
    "coindesk": RssSourceDefinition(
        key="coindesk",
        feed_url="https://www.coindesk.com/arc/outboundfeeds/rss/",
        authority_score=0.9,
        market_families=["crypto"],
        default_keywords=[
            "bitcoin",
            "ethereum",
            "crypto",
            "stablecoin",
            "defi",
            "web3",
            "blockchain",
        ],
        publisher="CoinDesk",
    ),
    "coinbase_status": RssSourceDefinition(
        key="coinbase_status",
        feed_url="https://status.coinbase.com/history.atom",
        authority_score=0.84,
        market_families=["crypto"],
        default_keywords=["coinbase", "exchange", "wallet", "outage", "incident", "trading"],
        publisher="Coinbase Status",
    ),
}


def crypto_sources_for_market_families(families: set[str]) -> list[RssSourceDefinition]:
    matched_sources = [
        source
        for source in CRYPTO_SOURCE_REGISTRY.values()
        if not source.market_families or bool(families & set(source.market_families))
    ]
    return matched_sources or list(CRYPTO_SOURCE_REGISTRY.values())
