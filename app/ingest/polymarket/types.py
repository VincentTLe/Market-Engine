from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.flow.types import OrderBookLevel, TradePrint

MarketFamilyName = Literal["us_macro", "crypto", "ai_megacap", "other"]


def from_unix_millis(timestamp_ms: int | str) -> datetime:
    raw_value = int(timestamp_ms)
    return datetime.fromtimestamp(raw_value / 1000, tz=UTC)


def from_unix_seconds(timestamp_s: int | str) -> datetime:
    raw_value = int(timestamp_s)
    return datetime.fromtimestamp(raw_value, tz=UTC)


class PolymarketMarket(BaseModel):
    id: str
    slug: str | None = None
    question: str
    condition_id: str
    question_id: str | None = None
    resolution_criteria: str | None = None
    market_family: MarketFamilyName = "other"
    outcomes: list[str] = Field(default_factory=list)
    outcome_prices: list[float] = Field(default_factory=list)
    yes_price: float | None = None
    no_price: float | None = None
    yes_token_id: str | None = None
    no_token_id: str | None = None
    active: bool = True
    closed: bool = False
    accepting_orders: bool = False
    enable_order_book: bool = False
    best_bid: float | None = None
    best_ask: float | None = None
    last_trade_price: float | None = None
    volume_24h: float | None = None
    liquidity: float | None = None
    end_date: datetime | None = None
    event_id: str | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_binary_yes_no(self) -> bool:
        return self.outcomes == ["Yes", "No"]


class ClobOrderBook(BaseModel):
    market: str
    asset_id: str
    observed_at: datetime
    bids: list[OrderBookLevel] = Field(default_factory=list)
    asks: list[OrderBookLevel] = Field(default_factory=list)
    min_order_size: float | None = None
    tick_size: float | None = None
    neg_risk: bool = False
    orderbook_hash: str | None = None

    @property
    def best_bid(self) -> float | None:
        if not self.bids:
            return None
        return max(level.price for level in self.bids)

    @property
    def best_ask(self) -> float | None:
        if not self.asks:
            return None
        return min(level.price for level in self.asks)


class PolymarketTrade(TradePrint):
    condition_id: str
    token_id: str
    title: str | None = None
    slug: str | None = None
    outcome: str | None = None


class StoredMarketMetadata(BaseModel):
    condition_id: str
    question_id: str | None = None
    event_id: str | None = None
    yes_token_id: str | None = None
    no_token_id: str | None = None
    outcomes: list[str] = Field(default_factory=list)
    outcome_prices: list[float] = Field(default_factory=list)
    accepting_orders: bool = False
    enable_order_book: bool = False
    best_bid: float | None = None
    best_ask: float | None = None
    last_trade_price: float | None = None
    volume_24h: float | None = None
    liquidity: float | None = None
    end_date: datetime | None = None
    raw_market: dict[str, Any] = Field(default_factory=dict)


class TrackedMarket(BaseModel):
    id: str
    slug: str | None = None
    question: str
    market_family: MarketFamilyName = "other"
    metadata: StoredMarketMetadata
