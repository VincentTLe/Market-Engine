from __future__ import annotations

from datetime import datetime
from typing import cast

from app.flow.types import OrderBookLevel
from app.ingest.polymarket.schemas import (
    ClobLevelPayload,
    ClobOrderBookPayload,
    DataTradePayload,
    GammaMarketPayload,
)
from app.ingest.polymarket.types import (
    ClobOrderBook,
    MarketFamilyName,
    PolymarketMarket,
    PolymarketTrade,
    from_unix_millis,
    from_unix_seconds,
)

US_MACRO_KEYWORDS = frozenset(
    {
        "cpi",
        "inflation",
        "fed",
        "fomc",
        "pce",
        "payroll",
        "unemployment",
        "jobs report",
        "gdp",
        "recession",
        "treasury",
        "yield",
        "tariff",
        "rate cut",
    }
)
CRYPTO_KEYWORDS = frozenset(
    {
        "bitcoin",
        "btc",
        "ethereum",
        "eth",
        "solana",
        "sol",
        "doge",
        "xrp",
        "crypto",
        "coin",
        "memecoin",
        "stablecoin",
    }
)
AI_MEGACAP_KEYWORDS = frozenset(
    {
        "openai",
        "anthropic",
        "xai",
        "grok",
        "gemini",
        "nvidia",
        "microsoft",
        "meta",
        "alphabet",
        "google",
        "amazon",
        "apple",
        "tesla",
        "ai ",
        "artificial intelligence",
        "chip",
    }
)


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if value in {None, ""}:
        return None
    normalized = cast(str, value).replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"Invalid ISO datetime: {value!r}") from exc


def infer_market_family(
    question: str,
    slug: str | None = None,
) -> MarketFamilyName:
    haystack = f"{question} {slug or ''}".lower()
    if any(keyword in haystack for keyword in US_MACRO_KEYWORDS):
        return "us_macro"
    if any(keyword in haystack for keyword in CRYPTO_KEYWORDS):
        return "crypto"
    if any(keyword in haystack for keyword in AI_MEGACAP_KEYWORDS):
        return "ai_megacap"
    return "other"


def normalize_market(payload: GammaMarketPayload) -> PolymarketMarket:
    yes_price = payload.outcome_prices[0] if payload.outcome_prices else payload.best_ask
    no_price = payload.outcome_prices[1] if len(payload.outcome_prices) > 1 else None
    event_id = payload.events[0].id if payload.events else None

    return PolymarketMarket(
        id=payload.id,
        slug=payload.slug,
        question=payload.question,
        condition_id=payload.condition_id,
        question_id=payload.question_id,
        resolution_criteria=payload.description,
        market_family=infer_market_family(payload.question, payload.slug),
        outcomes=list(payload.outcomes),
        outcome_prices=list(payload.outcome_prices),
        yes_price=yes_price,
        no_price=no_price,
        yes_token_id=payload.clob_token_ids[0] if payload.clob_token_ids else None,
        no_token_id=payload.clob_token_ids[1] if len(payload.clob_token_ids) > 1 else None,
        active=payload.active,
        closed=payload.closed,
        accepting_orders=payload.accepting_orders,
        enable_order_book=payload.enable_order_book,
        best_bid=payload.best_bid,
        best_ask=payload.best_ask,
        last_trade_price=payload.last_trade_price,
        volume_24h=payload.volume_24h,
        liquidity=payload.liquidity,
        end_date=_parse_iso_datetime(payload.end_date),
        event_id=event_id,
        raw_payload=payload.model_dump(mode="json", by_alias=True),
    )


def _normalize_levels(
    levels: list[ClobLevelPayload],
    *,
    descending: bool,
) -> list[OrderBookLevel]:
    normalized = [OrderBookLevel(price=level.price, size=level.size) for level in levels]
    return sorted(normalized, key=lambda item: item.price, reverse=descending)


def normalize_order_book(payload: ClobOrderBookPayload) -> ClobOrderBook:
    # Live responses are not always sorted, so we enforce price ordering here
    # before any best-bid / best-ask logic reads the book.
    return ClobOrderBook(
        market=payload.market,
        asset_id=payload.asset_id,
        observed_at=from_unix_millis(payload.timestamp_ms),
        bids=_normalize_levels(payload.bids, descending=True),
        asks=_normalize_levels(payload.asks, descending=False),
        min_order_size=payload.min_order_size,
        tick_size=payload.tick_size,
        neg_risk=payload.neg_risk,
        orderbook_hash=payload.orderbook_hash,
    )


def normalize_trade(payload: DataTradePayload) -> PolymarketTrade:
    return PolymarketTrade(
        condition_id=payload.condition_id,
        token_id=payload.asset,
        price=payload.price,
        size=payload.size,
        side="buy" if payload.side == "BUY" else "sell",
        traded_at=from_unix_seconds(payload.timestamp_s),
        title=payload.title,
        slug=payload.slug,
        outcome=payload.outcome,
    )
