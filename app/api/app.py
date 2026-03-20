from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, status

from app.api.router import build_api_router
from app.api.schemas import PipelineRunRequest, PipelineRunResponse
from app.core.config import FamilyConfig, Settings, get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import init_db
from app.flow.analyzer import analyze_flow
from app.flow.classifier import classify_flow
from app.flow.types import OrderBookSnapshot
from app.scenario.counterfactual import run_counterfactual
from app.scenario.engine import ScenarioEngine
from app.world_state.builder import build_world_state


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    await init_db()
    get_logger(component="api").info("api_startup")
    yield


def create_app(*, scenario_engine: ScenarioEngine | None = None) -> FastAPI:
    settings = get_settings()
    logger = get_logger(component="api")
    scenario_engine = scenario_engine or ScenarioEngine()
    app = FastAPI(
        title="Market Scenario Engine",
        version="0.1.0",
        lifespan=lifespan,
    )

    @app.get("/healthz")
    async def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/config")
    async def config_summary() -> dict[str, object]:
        return {
            "database_backend": settings.database_url.split(":", maxsplit=1)[0],
            "fetch_interval_minutes": settings.fetch_interval_minutes,
            "max_tracked_markets": settings.max_tracked_markets,
            "market_families": list(settings.family_config),
        }

    @app.post("/pipeline/run", response_model=PipelineRunResponse)
    async def run_pipeline(request: PipelineRunRequest) -> PipelineRunResponse:
        family_config = _resolve_family_config(settings, request.market_family)
        market_probability = request.market_probability
        if market_probability is None:
            market_probability = _derive_market_probability(request.snapshot)

        logger.info(
            "pipeline_run_start",
            market_id=request.market_id,
            market_family=request.market_family,
            history_points=len(request.history),
            trade_count=len(request.trades),
            evidence_count=len(request.evidence_items),
            counterfactual=request.counterfactual_override is not None,
        )

        flow_signal = analyze_flow(
            snapshot=request.snapshot,
            history=request.history,
            trades=request.trades,
            large_trade_threshold_usd=family_config.flow_large_trade_threshold_usd,
        )
        flow_classification = classify_flow(flow_signal)
        base_world_state = build_world_state(
            market_id=request.market_id,
            question=request.question,
            market_family=request.market_family,
            market_probability=market_probability,
            evidence_items=request.evidence_items,
            flow_signal=flow_signal,
            catalyst_horizon_days=family_config.catalyst_horizon_days,
            evidence_decay_hours=family_config.evidence_decay_hours,
        )
        if request.counterfactual_override is not None:
            world_state = base_world_state.apply_override(request.counterfactual_override)
            scenario = await run_counterfactual(
                base_world_state,
                request.counterfactual_override,
                engine=scenario_engine,
            )
        else:
            world_state = base_world_state
            scenario = await scenario_engine.run(world_state)

        logger.info(
            "pipeline_run_complete",
            market_id=request.market_id,
            engine_probability=scenario.engine_probability,
            market_probability=scenario.market_probability,
            delta=scenario.delta,
            confidence_band=scenario.confidence_band,
        )
        return PipelineRunResponse(
            market_id=request.market_id,
            market_family=request.market_family,
            market_probability=market_probability,
            flow_signal=flow_signal,
            flow_classification=flow_classification,
            world_state=world_state,
            scenario=scenario,
        )

    app.include_router(build_api_router())
    return app


app = create_app()


def _resolve_family_config(settings: Settings, market_family: str) -> FamilyConfig:
    family_config = settings.family_config.get(market_family)
    if family_config is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"Unknown market_family '{market_family}'. "
                f"Expected one of: {', '.join(settings.family_config)}"
            ),
        )
    return family_config


def _derive_market_probability(snapshot: OrderBookSnapshot) -> float:
    if snapshot.best_bid > snapshot.best_ask:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="snapshot.best_bid cannot exceed snapshot.best_ask",
        )

    midpoint = round((snapshot.best_bid + snapshot.best_ask) / 2, 3)
    if midpoint < 0 or midpoint > 1:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Derived market probability must be between 0 and 1",
        )
    return midpoint
