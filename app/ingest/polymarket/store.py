from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Market, MarketFamily, MarketSnapshot
from app.flow.analyzer import compute_spread_bps
from app.ingest.polymarket.types import (
    ClobOrderBook,
    MarketFamilyName,
    PolymarketMarket,
    StoredMarketMetadata,
    TrackedMarket,
)

# Polymarket documents that the UI falls back to last trade when the spread is
# wider than $0.10, because the midpoint stops being a useful displayed price.
DISPLAY_LAST_TRADE_SPREAD_THRESHOLD = 0.10
DEFAULT_UNKNOWN_MARKET_PRICE = 0.5


def _to_market_family(value: str) -> MarketFamily:
    try:
        return MarketFamily(value)
    except ValueError:
        return MarketFamily.OTHER


def _from_market_family(value: MarketFamily) -> MarketFamilyName:
    if value == MarketFamily.US_MACRO:
        return "us_macro"
    if value == MarketFamily.CRYPTO:
        return "crypto"
    if value == MarketFamily.AI_MEGACAP:
        return "ai_megacap"
    return "other"


def build_market_metadata(market: PolymarketMarket) -> StoredMarketMetadata:
    return StoredMarketMetadata(
        condition_id=market.condition_id,
        question_id=market.question_id,
        event_id=market.event_id,
        yes_token_id=market.yes_token_id,
        no_token_id=market.no_token_id,
        outcomes=list(market.outcomes),
        outcome_prices=list(market.outcome_prices),
        accepting_orders=market.accepting_orders,
        enable_order_book=market.enable_order_book,
        best_bid=market.best_bid,
        best_ask=market.best_ask,
        last_trade_price=market.last_trade_price,
        volume_24h=market.volume_24h,
        liquidity=market.liquidity,
        end_date=market.end_date,
        raw_market=dict(market.raw_payload),
    )


def read_market_metadata(market: Market) -> StoredMarketMetadata:
    return StoredMarketMetadata.model_validate(market.source_metadata or {})


def _to_tracked_market(market: Market) -> TrackedMarket:
    return TrackedMarket(
        id=market.id,
        slug=market.slug,
        question=market.question,
        market_family=_from_market_family(market.family),
        metadata=read_market_metadata(market),
    )


async def upsert_markets(
    session: AsyncSession,
    markets: Sequence[PolymarketMarket],
) -> int:
    stored_count = 0
    for market in markets:
        existing = await session.get(Market, market.id)
        metadata = build_market_metadata(market)
        if existing is None:
            session.add(
                Market(
                    id=market.id,
                    slug=market.slug,
                    question=market.question,
                    resolution_criteria=market.resolution_criteria,
                    family=_to_market_family(market.market_family),
                    is_active=market.active and not market.closed,
                    source_metadata=metadata.model_dump(mode="json"),
                )
            )
        else:
            existing.slug = market.slug
            existing.question = market.question
            existing.resolution_criteria = market.resolution_criteria
            existing.family = _to_market_family(market.market_family)
            existing.is_active = market.active and not market.closed
            existing.source_metadata = metadata.model_dump(mode="json")
        stored_count += 1
    return stored_count


async def load_tracked_markets(
    session: AsyncSession,
    *,
    limit: int,
    market_families: Sequence[MarketFamilyName] | None = None,
) -> list[TrackedMarket]:
    statement: Select[tuple[Market]] = select(Market).where(Market.is_active.is_(True))
    if market_families:
        statement = statement.where(
            Market.family.in_([_to_market_family(family) for family in market_families])
        )
    statement = statement.order_by(Market.updated_at.desc()).limit(limit)
    result = await session.execute(statement)
    return [_to_tracked_market(market) for market in result.scalars().all()]


def extract_yes_token_id(market: TrackedMarket) -> str | None:
    return market.metadata.yes_token_id


def _resolve_display_price(
    *,
    best_bid: float | None,
    best_ask: float | None,
    last_trade_price: float | None,
    fallback_yes_price: float | None,
) -> float:
    if best_bid is not None and best_ask is not None:
        if (
            (best_ask - best_bid) > DISPLAY_LAST_TRADE_SPREAD_THRESHOLD
            and last_trade_price is not None
        ):
            return round(last_trade_price, 3)
        return round((best_bid + best_ask) / 2, 3)
    if last_trade_price is not None:
        return round(last_trade_price, 3)
    if fallback_yes_price is not None:
        return round(fallback_yes_price, 3)
    return DEFAULT_UNKNOWN_MARKET_PRICE


def build_market_snapshot(
    market: TrackedMarket,
    order_book: ClobOrderBook,
) -> MarketSnapshot:
    metadata = market.metadata
    best_bid = order_book.best_bid
    best_ask = order_book.best_ask
    fallback_yes_price = metadata.outcome_prices[0] if metadata.outcome_prices else None
    yes_price = _resolve_display_price(
        best_bid=best_bid,
        best_ask=best_ask,
        last_trade_price=metadata.last_trade_price,
        fallback_yes_price=fallback_yes_price,
    )

    return MarketSnapshot(
        market_id=market.id,
        observed_at=order_book.observed_at,
        yes_price=yes_price,
        no_price=round(1 - yes_price, 3),
        best_bid=best_bid,
        best_ask=best_ask,
        spread_bps=(
            round(compute_spread_bps(best_bid, best_ask), 2)
            if best_bid is not None and best_ask is not None
            else None
        ),
        volume_24h=metadata.volume_24h,
        orderbook_json=order_book.model_dump(mode="json"),
    )
