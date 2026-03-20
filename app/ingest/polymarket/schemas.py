from __future__ import annotations

import json
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, field_validator


def _parse_json_encoded_list(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Expected a JSON-encoded list, got: {value!r}") from exc
    return value


class GammaEventPayload(BaseModel):
    id: str


class GammaMarketPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    id: str
    slug: str | None = None
    question: str
    condition_id: str = Field(alias="conditionId")
    question_id: str | None = Field(default=None, alias="questionID")
    description: str | None = None
    outcomes: list[str] = Field(default_factory=list)
    outcome_prices: list[float] = Field(default_factory=list, alias="outcomePrices")
    clob_token_ids: list[str] = Field(default_factory=list, alias="clobTokenIds")
    active: bool = False
    closed: bool = False
    accepting_orders: bool = Field(default=False, alias="acceptingOrders")
    enable_order_book: bool = Field(default=False, alias="enableOrderBook")
    best_bid: float | None = Field(default=None, alias="bestBid")
    best_ask: float | None = Field(default=None, alias="bestAsk")
    last_trade_price: float | None = Field(default=None, alias="lastTradePrice")
    volume_24h: float | None = Field(default=None, alias="volume24hr")
    liquidity: float | None = None
    end_date: str | None = Field(default=None, alias="endDate")
    events: list[GammaEventPayload] = Field(default_factory=list)

    @field_validator("outcomes", "outcome_prices", "clob_token_ids", mode="before")
    @classmethod
    def decode_json_lists(cls, value: Any) -> Any:
        parsed = _parse_json_encoded_list(value)
        if parsed is None:
            return []
        if not isinstance(parsed, list):
            raise ValueError("Expected a list payload")
        return parsed


class ClobLevelPayload(BaseModel):
    price: float
    size: float


class ClobOrderBookPayload(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    market: str
    asset_id: str = Field(alias="asset_id")
    timestamp_ms: int = Field(alias="timestamp")
    bids: list[ClobLevelPayload] = Field(default_factory=list)
    asks: list[ClobLevelPayload] = Field(default_factory=list)
    min_order_size: float | None = None
    tick_size: float | None = None
    neg_risk: bool = False
    orderbook_hash: str | None = Field(default=None, alias="hash")


class DataTradePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")

    side: Literal["BUY", "SELL"]
    asset: str
    condition_id: str = Field(alias="conditionId")
    size: float
    price: float
    timestamp_s: int = Field(alias="timestamp")
    title: str | None = None
    slug: str | None = None
    outcome: str | None = None


GAMMA_MARKETS_ADAPTER = TypeAdapter(list[GammaMarketPayload])
DATA_TRADES_ADAPTER = TypeAdapter(list[DataTradePayload])
