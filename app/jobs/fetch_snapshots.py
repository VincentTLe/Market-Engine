from __future__ import annotations

import asyncio

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import init_db, session_scope
from app.ingest.polymarket.client import PolymarketClobClient
from app.ingest.polymarket.normalize import normalize_order_book
from app.ingest.polymarket.store import (
    build_market_snapshot,
    extract_yes_token_id,
    load_tracked_markets,
)
from app.ingest.polymarket.types import ClobOrderBook, MarketFamilyName, TrackedMarket

TARGET_MARKET_FAMILIES: tuple[MarketFamilyName, ...] = ("us_macro", "crypto", "ai_megacap")


async def fetch_and_store_snapshots(
    *,
    client: PolymarketClobClient,
    limit: int,
) -> tuple[int, int, int]:
    async with session_scope() as session:
        markets = await load_tracked_markets(
            session,
            limit=limit,
            market_families=TARGET_MARKET_FAMILIES,
        )

    normalized_books: list[tuple[TrackedMarket, ClobOrderBook]] = []
    skipped_count = 0
    for market in markets:
        yes_token_id = extract_yes_token_id(market)
        if yes_token_id is None:
            skipped_count += 1
            continue

        book_payload = await client.get_order_book(yes_token_id)
        normalized_books.append((market, normalize_order_book(book_payload)))

    async with session_scope() as session:
        stored_count = 0
        for market, order_book in normalized_books:
            session.add(build_market_snapshot(market, order_book))
            stored_count += 1

    return len(markets), stored_count, skipped_count


async def main() -> None:
    settings = get_settings()
    logger = get_logger(job="fetch_snapshots", source="polymarket_clob")
    await init_db()
    async with PolymarketClobClient(settings=settings) as client:
        market_count, stored_count, skipped_count = await fetch_and_store_snapshots(
            client=client,
            limit=settings.max_tracked_markets,
        )

    logger.info(
        "snapshots_fetched",
        market_count=market_count,
        stored_count=stored_count,
        skipped_count=skipped_count,
    )


if __name__ == "__main__":
    asyncio.run(main())
