from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import cast

from sqlalchemy import Select, desc, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from app.db.models import (
    DailyLogRecord,
    EvidenceRecord,
    FlowSignalRecord,
    Market,
    MarketFamily,
    MarketSnapshot,
    RunType,
    ScenarioRunRecord,
)


@dataclass(slots=True)
class MarketOverviewBundle:
    market: Market
    latest_snapshot: MarketSnapshot | None
    latest_flow_signal: FlowSignalRecord | None
    latest_scenario_run: ScenarioRunRecord | None
    latest_daily_log: DailyLogRecord | None


@dataclass(slots=True)
class MarketCountsBundle:
    snapshots: int
    flow_signals: int
    scenario_runs: int
    daily_logs: int
    evidence_items: int


@dataclass(slots=True)
class MarketDetailBundle:
    overview: MarketOverviewBundle
    counts: MarketCountsBundle


def _market_filters(
    *,
    family: MarketFamily | None,
    active: bool | None,
    search: str | None,
) -> list[ColumnElement[bool]]:
    filters: list[ColumnElement[bool]] = []
    if family is not None:
        filters.append(Market.family == family)
    if active is not None:
        filters.append(Market.is_active.is_(active))
    if search:
        pattern = f"%{search.strip()}%"
        filters.append(or_(Market.question.ilike(pattern), Market.slug.ilike(pattern)))
    return filters


async def list_markets(
    session: AsyncSession,
    *,
    family: MarketFamily | None,
    active: bool | None,
    search: str | None,
    limit: int,
    offset: int,
) -> tuple[list[Market], int]:
    filters = _market_filters(family=family, active=active, search=search)
    count_statement = select(func.count()).select_from(Market)
    if filters:
        count_statement = count_statement.where(*filters)

    statement: Select[tuple[Market]] = select(Market)
    if filters:
        statement = statement.where(*filters)
    statement = statement.order_by(desc(Market.updated_at), desc(Market.id))
    statement = statement.offset(offset).limit(limit)

    markets = list((await session.execute(statement)).scalars().all())
    total = int(await session.scalar(count_statement) or 0)
    return markets, total


async def load_market_by_id(
    session: AsyncSession,
    *,
    market_id: str,
) -> Market | None:
    statement: Select[tuple[Market]] = select(Market).where(Market.id == market_id)
    return cast(Market | None, await session.scalar(statement))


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


async def load_latest_flow_signal(
    session: AsyncSession,
    *,
    market_id: str,
) -> FlowSignalRecord | None:
    statement: Select[tuple[FlowSignalRecord]] = (
        select(FlowSignalRecord)
        .where(FlowSignalRecord.market_id == market_id)
        .order_by(desc(FlowSignalRecord.observed_at), desc(FlowSignalRecord.id))
        .limit(1)
    )
    return cast(FlowSignalRecord | None, await session.scalar(statement))


async def load_latest_scenario_run(
    session: AsyncSession,
    *,
    market_id: str,
    run_type: RunType | None = None,
) -> ScenarioRunRecord | None:
    statement: Select[tuple[ScenarioRunRecord]] = select(ScenarioRunRecord).where(
        ScenarioRunRecord.market_id == market_id,
    )
    if run_type is not None:
        statement = statement.where(ScenarioRunRecord.run_type == run_type)
    statement = statement.order_by(
        desc(ScenarioRunRecord.observed_at),
        desc(ScenarioRunRecord.id),
    )
    statement = statement.limit(1)
    return cast(ScenarioRunRecord | None, await session.scalar(statement))


async def load_scenario_run_by_id(
    session: AsyncSession,
    *,
    market_id: str,
    scenario_run_id: int,
) -> ScenarioRunRecord | None:
    statement: Select[tuple[ScenarioRunRecord]] = select(ScenarioRunRecord).where(
        ScenarioRunRecord.market_id == market_id,
        ScenarioRunRecord.id == scenario_run_id,
    )
    return cast(ScenarioRunRecord | None, await session.scalar(statement))


async def list_scenario_runs(
    session: AsyncSession,
    *,
    market_id: str,
    run_type: RunType | None,
    limit: int,
    offset: int,
) -> tuple[list[ScenarioRunRecord], int]:
    filters: list[ColumnElement[bool]] = [ScenarioRunRecord.market_id == market_id]
    if run_type is not None:
        filters.append(ScenarioRunRecord.run_type == run_type)

    count_statement = select(func.count()).select_from(ScenarioRunRecord).where(*filters)
    statement: Select[tuple[ScenarioRunRecord]] = (
        select(ScenarioRunRecord)
        .where(*filters)
        .order_by(desc(ScenarioRunRecord.observed_at), desc(ScenarioRunRecord.id))
        .offset(offset)
        .limit(limit)
    )
    runs = list((await session.execute(statement)).scalars().all())
    total = int(await session.scalar(count_statement) or 0)
    return runs, total


async def load_latest_daily_log(
    session: AsyncSession,
    *,
    market_id: str,
) -> DailyLogRecord | None:
    statement: Select[tuple[DailyLogRecord]] = (
        select(DailyLogRecord)
        .where(DailyLogRecord.market_id == market_id)
        .order_by(desc(DailyLogRecord.log_date), desc(DailyLogRecord.id))
        .limit(1)
    )
    return cast(DailyLogRecord | None, await session.scalar(statement))


async def list_daily_logs(
    session: AsyncSession,
    *,
    market_id: str,
    start_date: date | None,
    end_date: date | None,
    limit: int,
    offset: int,
) -> tuple[list[DailyLogRecord], int]:
    filters: list[ColumnElement[bool]] = [DailyLogRecord.market_id == market_id]
    if start_date is not None:
        filters.append(DailyLogRecord.log_date >= start_date)
    if end_date is not None:
        filters.append(DailyLogRecord.log_date <= end_date)

    count_statement = select(func.count()).select_from(DailyLogRecord).where(*filters)
    statement: Select[tuple[DailyLogRecord]] = (
        select(DailyLogRecord)
        .where(*filters)
        .order_by(desc(DailyLogRecord.log_date), desc(DailyLogRecord.id))
        .offset(offset)
        .limit(limit)
    )
    logs = list((await session.execute(statement)).scalars().all())
    total = int(await session.scalar(count_statement) or 0)
    return logs, total


async def load_market_overview(
    session: AsyncSession,
    *,
    market: Market,
) -> MarketOverviewBundle:
    latest_snapshot = await load_latest_snapshot(session, market_id=market.id)
    latest_flow_signal = await load_latest_flow_signal(session, market_id=market.id)
    latest_scenario_run = await load_latest_scenario_run(session, market_id=market.id)
    latest_daily_log = await load_latest_daily_log(session, market_id=market.id)
    return MarketOverviewBundle(
        market=market,
        latest_snapshot=latest_snapshot,
        latest_flow_signal=latest_flow_signal,
        latest_scenario_run=latest_scenario_run,
        latest_daily_log=latest_daily_log,
    )


async def load_market_counts(
    session: AsyncSession,
    *,
    market_id: str,
) -> MarketCountsBundle:
    snapshot_count_statement = (
        select(func.count())
        .select_from(MarketSnapshot)
        .where(MarketSnapshot.market_id == market_id)
    )
    flow_signal_count_statement = (
        select(func.count())
        .select_from(FlowSignalRecord)
        .where(FlowSignalRecord.market_id == market_id)
    )
    scenario_run_count_statement = (
        select(func.count())
        .select_from(ScenarioRunRecord)
        .where(ScenarioRunRecord.market_id == market_id)
    )
    daily_log_count_statement = (
        select(func.count())
        .select_from(DailyLogRecord)
        .where(DailyLogRecord.market_id == market_id)
    )
    evidence_count_statement = (
        select(func.count())
        .select_from(EvidenceRecord)
        .where(EvidenceRecord.market_id == market_id)
    )
    snapshot_count = int(await session.scalar(snapshot_count_statement) or 0)
    flow_signal_count = int(await session.scalar(flow_signal_count_statement) or 0)
    scenario_run_count = int(await session.scalar(scenario_run_count_statement) or 0)
    daily_log_count = int(await session.scalar(daily_log_count_statement) or 0)
    evidence_count = int(await session.scalar(evidence_count_statement) or 0)
    return MarketCountsBundle(
        snapshots=snapshot_count,
        flow_signals=flow_signal_count,
        scenario_runs=scenario_run_count,
        daily_logs=daily_log_count,
        evidence_items=evidence_count,
    )


async def load_market_detail(
    session: AsyncSession,
    *,
    market: Market,
) -> MarketDetailBundle:
    return MarketDetailBundle(
        overview=await load_market_overview(session, market=market),
        counts=await load_market_counts(session, market_id=market.id),
    )
