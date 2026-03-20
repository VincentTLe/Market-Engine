from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class OrderBookLevel(BaseModel):
    price: float = Field(ge=0)
    size: float = Field(ge=0)


class TradePrint(BaseModel):
    price: float = Field(ge=0)
    size: float = Field(ge=0)
    side: Literal["buy", "sell"]
    traded_at: datetime

    @property
    def notional_usd(self) -> float:
        return self.price * self.size


class OrderBookSnapshot(BaseModel):
    market_id: str
    observed_at: datetime
    best_bid: float = Field(ge=0)
    best_ask: float = Field(ge=0)
    bids: list[OrderBookLevel] = Field(default_factory=list)
    asks: list[OrderBookLevel] = Field(default_factory=list)
    window_volume_usd: float = Field(default=0, ge=0)


class FlowSignal(BaseModel):
    market_id: str
    observed_at: datetime
    spread_bps: float = Field(ge=0)
    bid_ask_imbalance: float = Field(ge=-1, le=1)
    large_trade_ratio: float = Field(ge=0, le=1)
    volume_regime: Literal["quiet", "normal", "elevated", "spike"]
    spread_regime: Literal["tight", "normal", "wide"]
    information_arrival: bool
    flow_narrative: str
    diagnostic: dict[str, Any] = Field(default_factory=dict)
