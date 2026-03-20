from __future__ import annotations

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_session
from app.api.schemas import (
    DailyLogListResponse,
    MarketDetailResponse,
    MarketListResponse,
    ReplayResponse,
    ScenarioRunListResponse,
    ScenarioRunView,
    TraceExplorerResponse,
)
from app.api.serializers import (
    daily_log_list_response,
    market_detail_response,
    market_list_response,
    replay_response,
    scenario_run_list_response,
    scenario_run_response,
    trace_explorer_response,
)
from app.api.store import (
    list_daily_logs,
    list_markets,
    list_scenario_runs,
    load_latest_scenario_run,
    load_market_by_id,
    load_market_detail,
    load_market_overview,
    load_scenario_run_by_id,
)
from app.db.models import MarketFamily, RunType
from app.evals.replay import ReplayPoint, build_replay


def build_api_router() -> APIRouter:
    router = APIRouter()

    @router.get("/markets", response_model=MarketListResponse)
    async def list_markets_endpoint(
        session: Annotated[AsyncSession, Depends(get_session)],
        family: Annotated[MarketFamily | None, Query()] = None,
        active: Annotated[bool | None, Query()] = None,
        search: Annotated[str | None, Query(min_length=1)] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> MarketListResponse:
        markets, total = await list_markets(
            session,
            family=family,
            active=active,
            search=search,
            limit=limit,
            offset=offset,
        )
        bundles = [await load_market_overview(session, market=market) for market in markets]
        return market_list_response(bundles=bundles, total=total, limit=limit, offset=offset)

    @router.get("/markets/{market_id}", response_model=MarketDetailResponse)
    async def get_market_endpoint(
        market_id: str,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> MarketDetailResponse:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        bundle = await load_market_detail(session, market=market)
        return market_detail_response(bundle=bundle)

    @router.get("/markets/{market_id}/scenarios", response_model=ScenarioRunListResponse)
    async def list_scenario_runs_endpoint(
        market_id: str,
        session: Annotated[AsyncSession, Depends(get_session)],
        run_type: Annotated[RunType | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=100)] = 25,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> ScenarioRunListResponse:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        runs, total = await list_scenario_runs(
            session,
            market_id=market_id,
            run_type=run_type,
            limit=limit,
            offset=offset,
        )
        return scenario_run_list_response(runs=runs, total=total, limit=limit, offset=offset)

    @router.get("/markets/{market_id}/scenarios/latest", response_model=ScenarioRunView)
    async def latest_scenario_run_endpoint(
        market_id: str,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> ScenarioRunView:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        run = await load_latest_scenario_run(session, market_id=market_id)
        if run is None:
            raise _not_found("scenario run", market_id)
        return scenario_run_response(run=run)

    @router.get("/markets/{market_id}/scenarios/{scenario_run_id}", response_model=ScenarioRunView)
    async def scenario_run_detail_endpoint(
        market_id: str,
        scenario_run_id: int,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> ScenarioRunView:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        run = await load_scenario_run_by_id(
            session,
            market_id=market_id,
            scenario_run_id=scenario_run_id,
        )
        if run is None:
            raise _not_found("scenario run", f"{market_id}:{scenario_run_id}")
        return scenario_run_response(run=run)

    @router.get("/markets/{market_id}/traces/latest", response_model=TraceExplorerResponse)
    async def latest_trace_endpoint(
        market_id: str,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> TraceExplorerResponse:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        run = await load_latest_scenario_run(session, market_id=market_id)
        if run is None:
            raise _not_found("trace", market_id)
        return trace_explorer_response(run=run)

    @router.get(
        "/markets/{market_id}/traces/{scenario_run_id}",
        response_model=TraceExplorerResponse,
    )
    async def trace_detail_endpoint(
        market_id: str,
        scenario_run_id: int,
        session: Annotated[AsyncSession, Depends(get_session)],
    ) -> TraceExplorerResponse:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        run = await load_scenario_run_by_id(
            session,
            market_id=market_id,
            scenario_run_id=scenario_run_id,
        )
        if run is None:
            raise _not_found("trace", f"{market_id}:{scenario_run_id}")
        return trace_explorer_response(run=run)

    @router.get("/markets/{market_id}/daily-logs", response_model=DailyLogListResponse)
    async def list_daily_logs_endpoint(
        market_id: str,
        session: Annotated[AsyncSession, Depends(get_session)],
        start_date: Annotated[date | None, Query()] = None,
        end_date: Annotated[date | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=365)] = 31,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> DailyLogListResponse:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        logs, total = await list_daily_logs(
            session,
            market_id=market_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=offset,
        )
        return daily_log_list_response(logs=logs, total=total, limit=limit, offset=offset)

    @router.get("/markets/{market_id}/replay", response_model=ReplayResponse)
    async def replay_endpoint(
        market_id: str,
        session: Annotated[AsyncSession, Depends(get_session)],
        start_date: Annotated[date | None, Query()] = None,
        end_date: Annotated[date | None, Query()] = None,
        limit: Annotated[int, Query(ge=1, le=2000)] = 365,
    ) -> ReplayResponse:
        market = await load_market_by_id(session, market_id=market_id)
        if market is None:
            raise _not_found("market", market_id)
        logs, _ = await list_daily_logs(
            session,
            market_id=market_id,
            start_date=start_date,
            end_date=end_date,
            limit=limit,
            offset=0,
        )
        points = build_replay(
            [
                ReplayPoint(
                    market_id=log.market_id,
                    market_family=market.family.value,
                    question=market.question,
                    log_date=log.log_date,
                    observed_at=log.created_at,
                    p_market=log.p_market,
                    p_engine=log.p_engine,
                    delta=log.delta,
                    confidence_band=None,
                    flow_context=None,
                    top_evidence=list(log.top_evidence_json),
                    scenario_summary=log.scenario_summary,
                )
                for log in logs
            ]
        )
        return replay_response(market_id=market_id, points=points)

    return router


def _not_found(resource: str, identifier: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_404_NOT_FOUND,
        detail=f"{resource} '{identifier}' not found",
    )
