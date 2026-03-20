from __future__ import annotations

from typing import Any

from app.api.schemas import (
    DailyLogListResponse,
    DailyLogView,
    FlowSignalView,
    MarketCounts,
    MarketDetailResponse,
    MarketListResponse,
    MarketSnapshotView,
    MarketSummary,
    ReplayResponse,
    ScenarioRunListResponse,
    ScenarioRunView,
    TraceExplorerResponse,
)
from app.api.store import (
    MarketDetailBundle,
    MarketOverviewBundle,
)
from app.db.models import (
    DailyLogRecord,
    FlowSignalRecord,
    Market,
    MarketFamily,
    MarketSnapshot,
    ScenarioRunRecord,
)
from app.evals.replay import ReplayPoint
from app.scenario.output_schema import ScenarioNode


def _market_family_name(value: MarketFamily | str) -> str:
    if isinstance(value, MarketFamily):
        return value.value
    return str(value)


def _market_summary(
    *,
    market: Market,
    latest_snapshot: MarketSnapshot | None,
    latest_flow_signal: FlowSignalRecord | None,
    latest_scenario_run: ScenarioRunRecord | None,
    latest_daily_log: DailyLogRecord | None,
) -> MarketSummary:
    return MarketSummary(
        market_id=market.id,
        slug=market.slug,
        question=market.question,
        resolution_criteria=market.resolution_criteria,
        family=_market_family_name(market.family),
        is_active=market.is_active,
        latest_snapshot_at=latest_snapshot.observed_at if latest_snapshot else None,
        latest_flow_at=latest_flow_signal.observed_at if latest_flow_signal else None,
        latest_scenario_at=latest_scenario_run.observed_at if latest_scenario_run else None,
        latest_engine_probability=(
            latest_scenario_run.engine_probability if latest_scenario_run else None
        ),
        latest_market_probability=(
            latest_scenario_run.market_probability if latest_scenario_run else None
        ),
        latest_delta=latest_scenario_run.delta if latest_scenario_run else None,
        latest_confidence_band=(
            latest_scenario_run.confidence_band if latest_scenario_run else None
        ),
        latest_flow_narrative=(latest_flow_signal.flow_narrative if latest_flow_signal else None),
        latest_daily_log_date=latest_daily_log.log_date if latest_daily_log else None,
    )


def market_list_response(
    *,
    bundles: list[MarketOverviewBundle],
    total: int,
    limit: int,
    offset: int,
) -> MarketListResponse:
    return MarketListResponse(
        items=[
            _market_summary(
                market=bundle.market,
                latest_snapshot=bundle.latest_snapshot,
                latest_flow_signal=bundle.latest_flow_signal,
                latest_scenario_run=bundle.latest_scenario_run,
                latest_daily_log=bundle.latest_daily_log,
            )
            for bundle in bundles
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


def market_detail_response(
    *,
    bundle: MarketDetailBundle,
) -> MarketDetailResponse:
    overview = bundle.overview
    return MarketDetailResponse(
        market=_market_summary(
            market=overview.market,
            latest_snapshot=overview.latest_snapshot,
            latest_flow_signal=overview.latest_flow_signal,
            latest_scenario_run=overview.latest_scenario_run,
            latest_daily_log=overview.latest_daily_log,
        ),
        latest_snapshot=_snapshot_view(overview.latest_snapshot),
        latest_flow_signal=_flow_signal_view(overview.latest_flow_signal),
        latest_scenario=(
            _scenario_run_view(overview.latest_scenario_run)
            if overview.latest_scenario_run is not None
            else None
        ),
        latest_daily_log=(
            _daily_log_view(overview.latest_daily_log)
            if overview.latest_daily_log is not None
            else None
        ),
        counts=MarketCounts(
            snapshots=bundle.counts.snapshots,
            flow_signals=bundle.counts.flow_signals,
            scenario_runs=bundle.counts.scenario_runs,
            daily_logs=bundle.counts.daily_logs,
            evidence_items=bundle.counts.evidence_items,
        ),
    )


def scenario_run_list_response(
    *,
    runs: list[ScenarioRunRecord],
    total: int,
    limit: int,
    offset: int,
) -> ScenarioRunListResponse:
    return ScenarioRunListResponse(
        items=[_scenario_run_view(run) for run in runs],
        total=total,
        limit=limit,
        offset=offset,
    )


def scenario_run_response(*, run: ScenarioRunRecord) -> ScenarioRunView:
    return _scenario_run_view(run)


def daily_log_list_response(
    *,
    logs: list[DailyLogRecord],
    total: int,
    limit: int,
    offset: int,
) -> DailyLogListResponse:
    return DailyLogListResponse(
        items=[_daily_log_view(log) for log in logs],
        total=total,
        limit=limit,
        offset=offset,
    )


def replay_response(
    *,
    market_id: str,
    points: list[ReplayPoint],
) -> ReplayResponse:
    return ReplayResponse(market_id=market_id, points=points)


def trace_explorer_response(
    *,
    run: ScenarioRunRecord,
) -> TraceExplorerResponse:
    scenario_view = _scenario_run_view(run)
    trace_json = dict(run.trace_json or {})
    scenario_tree = [
        ScenarioNode.model_validate(item)
        for item in (run.scenario_json.get("scenarios", []) if run.scenario_json else [])
    ]
    role_traces: dict[str, Any] = {
        key: value
        for key, value in trace_json.items()
        if key not in {"reasoning_summary", "counterfactual_override"}
    }
    return TraceExplorerResponse(
        scenario_run=scenario_view,
        scenario_tree=scenario_tree,
        reasoning_summary=trace_json.get("reasoning_summary"),
        role_traces=role_traces,
    )


def _snapshot_view(record: MarketSnapshot | None) -> MarketSnapshotView | None:
    if record is None:
        return None
    return MarketSnapshotView(
        id=record.id,
        market_id=record.market_id,
        observed_at=record.observed_at,
        yes_price=record.yes_price,
        no_price=record.no_price,
        best_bid=record.best_bid,
        best_ask=record.best_ask,
        spread_bps=record.spread_bps,
        volume_24h=record.volume_24h,
        orderbook_json=record.orderbook_json,
    )


def _flow_signal_view(record: FlowSignalRecord | None) -> FlowSignalView | None:
    if record is None:
        return None
    return FlowSignalView(
        id=record.id,
        market_id=record.market_id,
        snapshot_id=record.snapshot_id,
        observed_at=record.observed_at,
        spread_bps=record.spread_bps,
        bid_ask_imbalance=record.bid_ask_imbalance,
        large_trade_ratio=record.large_trade_ratio,
        volume_regime=record.volume_regime,
        spread_regime=record.spread_regime,
        information_arrival=record.information_arrival,
        flow_narrative=record.flow_narrative,
        diagnostic_json=record.diagnostic_json,
    )


def _scenario_run_view(record: ScenarioRunRecord) -> ScenarioRunView:
    return ScenarioRunView(
        id=record.id,
        market_id=record.market_id,
        observed_at=record.observed_at,
        run_type=record.run_type,
        engine_probability=record.engine_probability,
        market_probability=record.market_probability,
        delta=record.delta,
        confidence_band=record.confidence_band,
        flow_context=record.flow_context,
        scenario_json=record.scenario_json,
        critique_json=record.critique_json,
        trace_json=record.trace_json,
        counterfactual_override=record.counterfactual_override,
        models_used=record.models_used,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )


def _daily_log_view(record: DailyLogRecord) -> DailyLogView:
    return DailyLogView(
        id=record.id,
        market_id=record.market_id,
        log_date=record.log_date,
        p_market=record.p_market,
        p_engine=record.p_engine,
        delta=record.delta,
        flow_signal_json=record.flow_signal_json,
        top_evidence_json=record.top_evidence_json,
        scenario_summary=record.scenario_summary,
        created_at=record.created_at,
        updated_at=record.updated_at,
    )
