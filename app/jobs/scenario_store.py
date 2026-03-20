from __future__ import annotations

from datetime import date, datetime
from typing import cast

from sqlalchemy import Select, desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    DailyLogRecord,
    FlowSignalRecord,
    MarketSnapshot,
    RunType,
    ScenarioRunRecord,
)
from app.flow.types import FlowSignal
from app.scenario.output_schema import ScenarioOutput


async def load_latest_snapshot(
    session: AsyncSession,
    *,
    market_id: str,
) -> MarketSnapshot | None:
    statement: Select[tuple[MarketSnapshot]] = (
        select(MarketSnapshot)
        .where(MarketSnapshot.market_id == market_id)
        .order_by(desc(MarketSnapshot.observed_at), desc(MarketSnapshot.id))
        .limit(1)
    )
    return cast(MarketSnapshot | None, await session.scalar(statement))


async def load_snapshot_history(
    session: AsyncSession,
    *,
    market_id: str,
    before_observed_at: datetime,
    limit: int,
) -> list[MarketSnapshot]:
    statement: Select[tuple[MarketSnapshot]] = (
        select(MarketSnapshot)
        .where(
            MarketSnapshot.market_id == market_id,
            MarketSnapshot.observed_at < before_observed_at,
        )
        .order_by(desc(MarketSnapshot.observed_at), desc(MarketSnapshot.id))
        .limit(limit)
    )
    return list((await session.execute(statement)).scalars().all())


async def create_flow_signal_record(
    session: AsyncSession,
    *,
    flow_signal: FlowSignal,
    snapshot_id: int,
) -> FlowSignalRecord:
    record = FlowSignalRecord(
        market_id=flow_signal.market_id,
        snapshot_id=snapshot_id,
        observed_at=flow_signal.observed_at,
        spread_bps=flow_signal.spread_bps,
        bid_ask_imbalance=flow_signal.bid_ask_imbalance,
        large_trade_ratio=flow_signal.large_trade_ratio,
        volume_regime=flow_signal.volume_regime,
        spread_regime=flow_signal.spread_regime,
        information_arrival=flow_signal.information_arrival,
        flow_narrative=flow_signal.flow_narrative,
        diagnostic_json=flow_signal.diagnostic,
    )
    session.add(record)
    await session.flush()
    return record


def _build_scenario_json(scenario: ScenarioOutput) -> dict[str, object]:
    return {
        "scenarios": [node.model_dump(mode="json") for node in scenario.scenarios],
        "key_unknowns": list(scenario.key_unknowns),
        "change_my_mind": list(scenario.change_my_mind),
        "evidence_ids_used": list(scenario.evidence_ids_used),
    }


def _extract_counterfactual_override(scenario: ScenarioOutput) -> dict[str, object] | None:
    override = scenario.trace_json.get("counterfactual_override")
    if not isinstance(override, dict):
        return None
    return dict(override)


async def create_scenario_run_record(
    session: AsyncSession,
    *,
    scenario: ScenarioOutput,
    observed_at: datetime,
) -> ScenarioRunRecord:
    record = ScenarioRunRecord(
        market_id=scenario.market_id,
        observed_at=observed_at,
        run_type=(
            RunType.COUNTERFACTUAL
            if scenario.run_type == "counterfactual"
            else RunType.NORMAL
        ),
        engine_probability=scenario.engine_probability,
        market_probability=scenario.market_probability,
        delta=scenario.delta,
        confidence_band=scenario.confidence_band,
        flow_context=scenario.flow_context,
        scenario_json=_build_scenario_json(scenario),
        critique_json={"change_my_mind": list(scenario.change_my_mind)},
        trace_json=dict(scenario.trace_json),
        counterfactual_override=_extract_counterfactual_override(scenario),
        models_used=dict(scenario.models_used),
    )
    session.add(record)
    await session.flush()
    return record


async def upsert_daily_log_record(
    session: AsyncSession,
    *,
    market_id: str,
    log_date: date,
    p_market: float,
    p_engine: float,
    delta: float,
    flow_signal: FlowSignal,
    top_evidence: list[str],
    scenario_summary: str,
) -> DailyLogRecord:
    statement: Select[tuple[DailyLogRecord]] = select(DailyLogRecord).where(
        DailyLogRecord.market_id == market_id,
        DailyLogRecord.log_date == log_date,
    )
    existing = await session.scalar(statement)
    if existing is None:
        existing = DailyLogRecord(
            market_id=market_id,
            log_date=log_date,
            p_market=p_market,
            p_engine=p_engine,
            delta=delta,
            flow_signal_json=flow_signal.model_dump(mode="json"),
            top_evidence_json=top_evidence,
            scenario_summary=scenario_summary,
        )
        session.add(existing)
    else:
        existing.p_market = p_market
        existing.p_engine = p_engine
        existing.delta = delta
        existing.flow_signal_json = flow_signal.model_dump(mode="json")
        existing.top_evidence_json = top_evidence
        existing.scenario_summary = scenario_summary

    await session.flush()
    return existing
