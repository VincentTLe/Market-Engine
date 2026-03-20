from __future__ import annotations

from datetime import date, datetime
from typing import Any, Self

from pydantic import BaseModel, Field, model_validator

from app.db.models import RunType
from app.evals.replay import ReplayPoint
from app.flow.classifier import FlowClassification
from app.flow.types import FlowSignal, OrderBookSnapshot, TradePrint
from app.scenario.output_schema import ScenarioNode, ScenarioOutput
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


class MarketSummary(BaseModel):
    market_id: str
    slug: str | None
    question: str
    resolution_criteria: str | None
    family: str
    is_active: bool
    latest_snapshot_at: datetime | None = None
    latest_flow_at: datetime | None = None
    latest_scenario_at: datetime | None = None
    latest_engine_probability: float | None = Field(default=None, ge=0, le=1)
    latest_market_probability: float | None = Field(default=None, ge=0, le=1)
    latest_delta: float | None = None
    latest_confidence_band: str | None = None
    latest_flow_narrative: str | None = None
    latest_daily_log_date: date | None = None


class MarketCounts(BaseModel):
    snapshots: int = Field(ge=0)
    flow_signals: int = Field(ge=0)
    scenario_runs: int = Field(ge=0)
    daily_logs: int = Field(ge=0)
    evidence_items: int = Field(ge=0)


class MarketSnapshotView(BaseModel):
    id: int
    market_id: str
    observed_at: datetime
    yes_price: float = Field(ge=0, le=1)
    no_price: float = Field(ge=0, le=1)
    best_bid: float | None = Field(default=None, ge=0, le=1)
    best_ask: float | None = Field(default=None, ge=0, le=1)
    spread_bps: float | None = None
    volume_24h: float | None = Field(default=None, ge=0)
    orderbook_json: dict[str, Any] | None = None


class FlowSignalView(BaseModel):
    id: int
    market_id: str
    snapshot_id: int | None
    observed_at: datetime
    spread_bps: float
    bid_ask_imbalance: float
    large_trade_ratio: float
    volume_regime: str
    spread_regime: str
    information_arrival: bool
    flow_narrative: str
    diagnostic_json: dict[str, Any] | None = None


class ScenarioRunView(BaseModel):
    id: int
    market_id: str
    observed_at: datetime
    run_type: RunType
    engine_probability: float = Field(ge=0, le=1)
    market_probability: float | None = Field(default=None, ge=0, le=1)
    delta: float | None = None
    confidence_band: str
    flow_context: str | None = None
    scenario_json: dict[str, Any]
    critique_json: dict[str, Any] | None = None
    trace_json: dict[str, Any] | None = None
    counterfactual_override: dict[str, Any] | None = None
    models_used: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime


class TraceExplorerResponse(BaseModel):
    scenario_run: ScenarioRunView
    scenario_tree: list[ScenarioNode]
    reasoning_summary: str | None = None
    role_traces: dict[str, Any]


class DailyLogView(BaseModel):
    id: int
    market_id: str
    log_date: date
    p_market: float = Field(ge=0, le=1)
    p_engine: float = Field(ge=0, le=1)
    delta: float
    flow_signal_json: dict[str, Any] | None = None
    top_evidence_json: list[str]
    scenario_summary: str
    created_at: datetime
    updated_at: datetime


class MarketDetailResponse(BaseModel):
    market: MarketSummary
    latest_snapshot: MarketSnapshotView | None = None
    latest_flow_signal: FlowSignalView | None = None
    latest_scenario: ScenarioRunView | None = None
    latest_daily_log: DailyLogView | None = None
    counts: MarketCounts


class MarketListResponse(BaseModel):
    items: list[MarketSummary]
    total: int
    limit: int
    offset: int


class ScenarioRunListResponse(BaseModel):
    items: list[ScenarioRunView]
    total: int
    limit: int
    offset: int


class DailyLogListResponse(BaseModel):
    items: list[DailyLogView]
    total: int
    limit: int
    offset: int


class ReplayResponse(BaseModel):
    market_id: str
    points: list[ReplayPoint]
