from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from app.core.config import FamilyConfig
from app.db.models import MarketSnapshot
from app.flow.analyzer import analyze_flow
from app.flow.types import FlowSignal, OrderBookLevel, OrderBookSnapshot, TradePrint
from app.ingest.polymarket.normalize import normalize_trade
from app.ingest.polymarket.schemas import DataTradePayload
from app.ingest.polymarket.types import TrackedMarket
from app.scenario.engine import ScenarioEngine
from app.scenario.output_schema import ScenarioOutput
from app.world_state.builder import build_world_state
from app.world_state.types import EvidenceItem, WorldState

# A dozen recent snapshots is enough to establish coarse spread/volume baselines
# without turning the job into a heavy replay query.
DEFAULT_SNAPSHOT_HISTORY_LIMIT = 12

# Fifty recent trades gives a usable large-trade mix for our current heuristic
# without overfetching from the public data API.
DEFAULT_TRADE_FETCH_LIMIT = 50

# World-state ranking is most useful with a short evidence slate. Beyond the
# first 8-10 items, heuristic summarization gets noisy quickly.
DEFAULT_EVIDENCE_LIMIT = 8

# Daily logs should surface the most relevant few headlines, not the full pool.
DAILY_LOG_TOP_EVIDENCE_LIMIT = 3


class SupportsTradeFetch(Protocol):
    async def list_trades(
        self,
        *,
        condition_ids: Sequence[str] | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[DataTradePayload]: ...


@dataclass(slots=True)
class MarketScenarioArtifacts:
    market: TrackedMarket
    snapshot_id: int
    observed_at: datetime
    market_probability: float
    flow_signal: FlowSignal
    world_state: WorldState
    scenario: ScenarioOutput


def _parse_orderbook_levels(payload: object) -> list[OrderBookLevel]:
    if not isinstance(payload, list):
        return []

    levels: list[OrderBookLevel] = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        price = item.get("price")
        size = item.get("size")
        if isinstance(price, (int, float)) and isinstance(size, (int, float)):
            levels.append(OrderBookLevel(price=float(price), size=float(size)))
    return levels


def _derive_window_volume(
    *,
    current_volume_24h: float | None,
    previous_volume_24h: float | None,
) -> float:
    if current_volume_24h is None:
        return 0.0
    if previous_volume_24h is None:
        return max(current_volume_24h, 0.0)
    return max(current_volume_24h - previous_volume_24h, 0.0)


def _record_to_orderbook_snapshot(
    record: MarketSnapshot,
    *,
    previous_volume_24h: float | None,
) -> OrderBookSnapshot:
    if record.best_bid is None or record.best_ask is None:
        raise ValueError(
            f"Snapshot {record.id} for market {record.market_id} is missing best bid/ask."
        )

    payload = record.orderbook_json or {}
    bids = _parse_orderbook_levels(payload.get("bids"))
    asks = _parse_orderbook_levels(payload.get("asks"))
    if not bids:
        bids = [OrderBookLevel(price=record.best_bid, size=0.0)]
    if not asks:
        asks = [OrderBookLevel(price=record.best_ask, size=0.0)]

    return OrderBookSnapshot(
        market_id=record.market_id,
        observed_at=record.observed_at,
        best_bid=record.best_bid,
        best_ask=record.best_ask,
        bids=bids,
        asks=asks,
        window_volume_usd=_derive_window_volume(
            current_volume_24h=record.volume_24h,
            previous_volume_24h=previous_volume_24h,
        ),
    )


def build_snapshot_context(
    *,
    latest_snapshot: MarketSnapshot,
    history_snapshots: Sequence[MarketSnapshot],
) -> tuple[OrderBookSnapshot, list[OrderBookSnapshot]]:
    ordered_records = sorted(
        [*history_snapshots, latest_snapshot],
        key=lambda record: record.observed_at,
    )

    converted: list[OrderBookSnapshot] = []
    previous_volume_24h: float | None = None
    for record in ordered_records:
        converted.append(
            _record_to_orderbook_snapshot(
                record,
                previous_volume_24h=previous_volume_24h,
            )
        )
        if record.volume_24h is not None:
            previous_volume_24h = record.volume_24h

    current_snapshot = converted[-1]
    return current_snapshot, converted[:-1]


async def fetch_recent_trades(
    client: SupportsTradeFetch,
    *,
    market: TrackedMarket,
    limit: int = DEFAULT_TRADE_FETCH_LIMIT,
) -> list[TradePrint]:
    payloads = await client.list_trades(
        condition_ids=[market.metadata.condition_id],
        limit=limit,
    )
    return [normalize_trade(payload) for payload in payloads]


def summarize_scenario_output(scenario: ScenarioOutput) -> str:
    branch_summary = ", ".join(f"{node.name} {node.p:.0%}" for node in scenario.scenarios)
    market_probability = (
        f"{scenario.market_probability:.1%}" if scenario.market_probability is not None else "n/a"
    )
    return (
        f"Engine {scenario.engine_probability:.1%} vs market {market_probability}. "
        f"Branches: {branch_summary}."
    )


async def run_market_scenario(
    *,
    market: TrackedMarket,
    latest_snapshot: MarketSnapshot,
    history_snapshots: Sequence[MarketSnapshot],
    trades: Sequence[TradePrint],
    evidence_items: list[EvidenceItem],
    family_config: FamilyConfig,
    scenario_engine: ScenarioEngine,
) -> MarketScenarioArtifacts:
    current_snapshot, history = build_snapshot_context(
        latest_snapshot=latest_snapshot,
        history_snapshots=history_snapshots,
    )
    flow_signal = analyze_flow(
        snapshot=current_snapshot,
        history=history,
        trades=trades,
        large_trade_threshold_usd=family_config.flow_large_trade_threshold_usd,
    )
    world_state = build_world_state(
        market_id=market.id,
        question=market.question,
        market_family=market.market_family,
        market_probability=latest_snapshot.yes_price,
        evidence_items=evidence_items,
        flow_signal=flow_signal,
        catalyst_horizon_days=family_config.catalyst_horizon_days,
        evidence_decay_hours=family_config.evidence_decay_hours,
    )
    scenario = await scenario_engine.run(world_state)
    return MarketScenarioArtifacts(
        market=market,
        snapshot_id=latest_snapshot.id,
        observed_at=latest_snapshot.observed_at,
        market_probability=latest_snapshot.yes_price,
        flow_signal=flow_signal,
        world_state=world_state,
        scenario=scenario,
    )
