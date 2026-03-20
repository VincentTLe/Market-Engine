from __future__ import annotations

import asyncio

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import init_db, session_scope
from app.ingest.polymarket.client import PolymarketGammaClient
from app.ingest.polymarket.normalize import normalize_market
from app.ingest.polymarket.store import upsert_markets


async def fetch_and_store_markets(
    *,
    client: PolymarketGammaClient,
    limit: int,
) -> tuple[int, int]:
    payloads = await client.list_markets(limit=limit)
    markets = [
        market
        for market in (normalize_market(payload) for payload in payloads)
        if market.is_binary_yes_no and market.enable_order_book
    ]
    async with session_scope() as session:
        stored_count = await upsert_markets(session, markets)
    return len(markets), stored_count


async def main() -> None:
    settings = get_settings()
    logger = get_logger(job="fetch_markets", source="polymarket")
    await init_db()
    async with PolymarketGammaClient(settings=settings) as client:
        fetched_count, stored_count = await fetch_and_store_markets(
            client=client,
            limit=settings.max_tracked_markets,
        )

    logger.info(
        "markets_fetched",
        fetched_count=fetched_count,
        stored_count=stored_count,
        max_tracked_markets=settings.max_tracked_markets,
    )


if __name__ == "__main__":
    asyncio.run(main())
