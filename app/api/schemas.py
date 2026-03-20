from __future__ import annotations

from typing import Any, Self

from pydantic import BaseModel, Field, model_validator

from app.flow.classifier import FlowClassification
from app.flow.types import FlowSignal, OrderBookSnapshot, TradePrint
from app.scenario.output_schema import ScenarioOutput
from app.world_state.types import EvidenceItem, WorldState


class PipelineRunRequest(BaseModel):
    market_id: str
    question: str
    market_family: str
    market_probability: float | None = Field(default=None, ge=0, le=1)
    snapshot: OrderBookSnapshot
    history: list[OrderBookSnapshot] = Field(default_factory=list)
    trades: list[TradePrint] = Field(default_factory=list)
    evidence_items: list[EvidenceItem] = Field(default_factory=list)
    counterfactual_override: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_market_ids(self) -> Self:
        if self.snapshot.market_id != self.market_id:
            raise ValueError("snapshot.market_id must match market_id")
        if any(snapshot.market_id != self.market_id for snapshot in self.history):
            raise ValueError("all history snapshots must match market_id")
        return self


class PipelineRunResponse(BaseModel):
    market_id: str
    market_family: str
    market_probability: float = Field(ge=0, le=1)
    flow_signal: FlowSignal
    flow_classification: FlowClassification
    world_state: WorldState
    scenario: ScenarioOutput
