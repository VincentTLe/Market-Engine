from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.flow.types import FlowSignal


class FlowClassification(BaseModel):
    label: Literal["informed", "mixed", "noise"]
    confidence: float = Field(ge=0, le=1)
    reasons: list[str] = Field(default_factory=list)


def classify_flow(signal: FlowSignal) -> FlowClassification:
    reasons: list[str] = []
    score = 0.0

    if signal.information_arrival:
        reasons.append("volume rose while the spread tightened")
        score += 0.35
    if abs(signal.bid_ask_imbalance) >= 0.35:
        reasons.append("orderbook imbalance is directional")
        score += 0.25
    if signal.large_trade_ratio >= 0.5:
        reasons.append("large trades dominate recent notional")
        score += 0.25
    if signal.volume_regime == "spike":
        reasons.append("volume is in spike regime")
        score += 0.15
    if signal.volume_regime == "quiet" and signal.large_trade_ratio < 0.2:
        reasons.append("quiet tape with small trades")
        score -= 0.25
    if abs(signal.bid_ask_imbalance) < 0.1:
        reasons.append("bid and ask pressure are roughly balanced")
        score -= 0.15

    if score >= 0.55:
        label: Literal["informed", "mixed", "noise"] = "informed"
    elif score <= 0.05:
        label = "noise"
    else:
        label = "mixed"

    confidence = min(1.0, max(0.1, 0.5 + abs(score - 0.3)))
    return FlowClassification(label=label, confidence=round(confidence, 3), reasons=reasons)
