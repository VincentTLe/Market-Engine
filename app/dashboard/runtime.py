from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, cast

from app.api.store import load_latest_flow_signal, load_latest_scenario_run, load_market_by_id
from app.core.config import get_settings
from app.db.models import FlowSignalRecord, Market, RunType, ScenarioRunRecord
from app.db.session import session_scope
from app.flow.analyzer import analyze_flow
from app.flow.types import FlowSignal
from app.ingest.evidence_store import load_relevant_evidence
from app.ingest.polymarket.store import read_market_metadata
from app.ingest.polymarket.types import TrackedMarket
from app.jobs.scenario_runtime import build_snapshot_context
from app.jobs.scenario_store import (
    create_scenario_run_record,
    load_latest_snapshot,
    load_snapshot_history,
)
from app.scenario.counterfactual import diff_scenario_outputs, run_counterfactual
from app.scenario.engine import ScenarioEngine
from app.scenario.output_schema import ScenarioNode, ScenarioOutput
from app.world_state.builder import build_world_state
from app.world_state.types import WorldState

DEFAULT_COUNTERFACTUAL_HISTORY_LIMIT = 12
DEFAULT_COUNTERFACTUAL_EVIDENCE_LIMIT = 8


@dataclass(slots=True)
class CounterfactualExperiment:
    base_world_state: WorldState
    mutated_world_state: WorldState
    base_run: ScenarioOutput | None
    counterfactual_run: ScenarioOutput
    diff: dict[str, float | None]
    saved_run_id: int | None = None


def build_counterfactual_override(
    *,
    market_probability: float,
    base_flow_signal: dict[str, Any] | None,
    bid_ask_imbalance: float | None,
    large_trade_ratio: float | None,
    spread_bps: float | None,
    information_arrival: bool | None,
    flow_narrative: str | None,
    summary: str | None,
    top_unknowns_text: str | None,
) -> dict[str, Any]:
    override: dict[str, Any] = {"market_probability": round(market_probability, 3)}

    if base_flow_signal is not None:
        flow_signal = {
            "market_id": base_flow_signal.get("market_id"),
            "observed_at": base_flow_signal.get("observed_at"),
            "spread_bps": spread_bps
            if spread_bps is not None
            else base_flow_signal.get("spread_bps", 0.0),
            "bid_ask_imbalance": bid_ask_imbalance
            if bid_ask_imbalance is not None
            else base_flow_signal.get("bid_ask_imbalance", 0.0),
            "large_trade_ratio": large_trade_ratio
            if large_trade_ratio is not None
            else base_flow_signal.get("large_trade_ratio", 0.0),
            "volume_regime": base_flow_signal.get("volume_regime", "normal"),
            "spread_regime": base_flow_signal.get("spread_regime", "normal"),
            "information_arrival": information_arrival
            if information_arrival is not None
            else bool(base_flow_signal.get("information_arrival", False)),
            "flow_narrative": flow_narrative
            if flow_narrative is not None
            else str(base_flow_signal.get("flow_narrative", "")),
            "diagnostic": base_flow_signal.get("diagnostic_json")
            or base_flow_signal.get("diagnostic")
            or {},
        }
        override["flow_signal"] = flow_signal

    if summary and summary.strip():
        override["summary"] = summary.strip()

    top_unknowns = [
        item.strip()
        for item in (top_unknowns_text or "").split(",")
        if item.strip()
    ]
    if top_unknowns:
        override["top_unknowns"] = top_unknowns

    return override


def run_counterfactual_experiment_sync(
    *,
    market_id: str,
    override: dict[str, Any],
    persist: bool = False,
) -> CounterfactualExperiment:
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(
            run_counterfactual_experiment(
                market_id=market_id,
                override=override,
                persist=persist,
            )
        )
    raise RuntimeError("run_counterfactual_experiment_sync cannot run inside an active event loop.")


def _tracked_market_from_record(record: Market) -> TrackedMarket:
    metadata = read_market_metadata(record)
    return TrackedMarket(
        id=record.id,
        slug=record.slug,
        question=record.question,
        market_family=record.family.value,
        metadata=metadata,
    )


def _flow_signal_from_record(record: FlowSignalRecord) -> FlowSignal:
    return FlowSignal(
        market_id=record.market_id,
        observed_at=record.observed_at,
        spread_bps=record.spread_bps,
        bid_ask_imbalance=record.bid_ask_imbalance,
        large_trade_ratio=record.large_trade_ratio,
        volume_regime=cast(Any, record.volume_regime),
        spread_regime=cast(Any, record.spread_regime),
        information_arrival=record.information_arrival,
        flow_narrative=record.flow_narrative,
        diagnostic=record.diagnostic_json or {},
    )


def _scenario_output_from_record(record: ScenarioRunRecord) -> ScenarioOutput:
    scenario_json = record.scenario_json or {}
    scenarios_raw = scenario_json.get("scenarios") or []
    return ScenarioOutput(
        market_id=record.market_id,
        run_type=record.run_type.value,
        engine_probability=record.engine_probability,
        market_probability=record.market_probability,
        delta=record.delta,
        confidence_band=cast(Any, record.confidence_band),
        flow_context=record.flow_context,
        scenarios=[
            ScenarioNode.model_validate(item)
            for item in scenarios_raw
            if isinstance(item, dict)
        ],
        key_unknowns=[
            str(item) for item in scenario_json.get("key_unknowns", []) if item
        ],
        change_my_mind=[
            str(item) for item in scenario_json.get("change_my_mind", []) if item
        ],
        evidence_ids_used=[
            str(item) for item in scenario_json.get("evidence_ids_used", []) if item
        ],
        models_used=dict(record.models_used or {}),
        trace_json=dict(record.trace_json or {}),
    )


async def _resolve_base_world_state(*, market_id: str) -> tuple[WorldState, ScenarioOutput | None]:
    settings = get_settings()

    async with session_scope() as session:
        market_record = await load_market_by_id(session, market_id=market_id)
        if market_record is None:
            raise ValueError(f"market '{market_id}' not found")

        tracked_market = _tracked_market_from_record(market_record)
        family_config = settings.family_config.get(tracked_market.market_family)
        if family_config is None:
            raise ValueError(f"unknown family config for market '{market_id}'")

        latest_snapshot = await load_latest_snapshot(session, market_id=market_id)
        if latest_snapshot is None:
            raise ValueError(f"market '{market_id}' has no snapshot to build from")

        history_snapshots = await load_snapshot_history(
            session,
            market_id=market_id,
            before_observed_at=latest_snapshot.observed_at,
            limit=DEFAULT_COUNTERFACTUAL_HISTORY_LIMIT,
        )
        latest_flow_signal_record = await load_latest_flow_signal(session, market_id=market_id)
        latest_run_record = await load_latest_scenario_run(
            session,
            market_id=market_id,
            run_type=RunType.NORMAL,
        )
        evidence_items = await load_relevant_evidence(
            session,
            market=tracked_market,
            limit=DEFAULT_COUNTERFACTUAL_EVIDENCE_LIMIT,
        )

    if latest_flow_signal_record is not None:
        flow_signal = _flow_signal_from_record(latest_flow_signal_record)
    else:
        current_snapshot, history = build_snapshot_context(
            latest_snapshot=latest_snapshot,
            history_snapshots=history_snapshots,
        )
        flow_signal = analyze_flow(
            snapshot=current_snapshot,
            history=history,
            trades=[],
            large_trade_threshold_usd=family_config.flow_large_trade_threshold_usd,
        )

    world_state = build_world_state(
        market_id=tracked_market.id,
        question=tracked_market.question,
        market_family=tracked_market.market_family,
        market_probability=latest_snapshot.yes_price,
        evidence_items=evidence_items,
        flow_signal=flow_signal,
        catalyst_horizon_days=family_config.catalyst_horizon_days,
        evidence_decay_hours=family_config.evidence_decay_hours,
    )
    base_run = (
        _scenario_output_from_record(latest_run_record)
        if latest_run_record is not None
        else None
    )
    return world_state, base_run


async def run_counterfactual_experiment(
    *,
    market_id: str,
    override: dict[str, Any],
    persist: bool = False,
) -> CounterfactualExperiment:
    base_world_state, base_run = await _resolve_base_world_state(market_id=market_id)
    mutated_world_state = base_world_state.apply_override(override)

    scenario_engine = ScenarioEngine()
    counterfactual_run = await run_counterfactual(
        base_world_state,
        override,
        engine=scenario_engine,
    )
    diff = (
        diff_scenario_outputs(base_run, counterfactual_run)
        if base_run is not None
        else {"engine_probability_delta": None, "market_probability_delta": None}
    )

    saved_run_id: int | None = None
    if persist:
        async with session_scope() as session:
            record = await create_scenario_run_record(
                session,
                scenario=counterfactual_run,
                observed_at=datetime.now(UTC),
            )
            saved_run_id = record.id

    return CounterfactualExperiment(
        base_world_state=base_world_state,
        mutated_world_state=mutated_world_state,
        base_run=base_run,
        counterfactual_run=counterfactual_run,
        diff=diff,
        saved_run_id=saved_run_id,
    )
