from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from app.core.config import Settings, get_settings
from app.core.logging import get_logger
from app.db.session import init_db
from app.ingest.macro import FredClient
from app.ingest.polymarket.client import (
    PolymarketClobClient,
    PolymarketDataClient,
    PolymarketGammaClient,
)
from app.ingest.rss import RssFeedClient
from app.jobs.fetch_evidence import DEFAULT_FEED_ITEMS_PER_SOURCE, fetch_and_store_evidence
from app.jobs.fetch_markets import fetch_and_store_markets
from app.jobs.fetch_snapshots import fetch_and_store_snapshots
from app.jobs.manifest import (
    PipelineMode,
    PipelineRunManifest,
    PipelineStageResult,
    PipelineStageStatus,
    build_status_report,
    new_run_id,
    write_manifest,
)
from app.jobs.run_scenarios import fetch_and_store_scenarios
from app.jobs.scenario_runtime import (
    DEFAULT_EVIDENCE_LIMIT,
    DEFAULT_SNAPSHOT_HISTORY_LIMIT,
    DEFAULT_TRADE_FETCH_LIMIT,
)
from app.scenario.engine import ScenarioEngine
from app.world_state.semantic import SemanticEvidenceIndex


@dataclass(slots=True)
class PipelineLimits:
    market_limit: int
    tracked_market_limit: int
    snapshot_history_limit: int
    evidence_limit: int
    trade_limit: int
    feed_items_per_source: int


@dataclass(slots=True)
class PipelinePlan:
    mode: PipelineMode
    limits: PipelineLimits
    run_ingest: bool
    run_scenarios: bool
    allow_partial_failure: bool


def _build_settings_snapshot(settings: Settings) -> dict[str, object]:
    return {
        "database_backend": settings.database_url.split(":", maxsplit=1)[0],
        "fetch_interval_minutes": settings.fetch_interval_minutes,
        "max_tracked_markets": settings.max_tracked_markets,
        "demo_max_markets": settings.demo_max_markets,
        "demo_trade_limit": settings.demo_trade_limit,
        "demo_snapshot_history_limit": settings.demo_snapshot_history_limit,
        "demo_evidence_limit": settings.demo_evidence_limit,
        "demo_feed_items_per_source": settings.demo_feed_items_per_source,
    }


def resolve_pipeline_plan(settings: Settings, mode: PipelineMode) -> PipelinePlan:
    if mode == PipelineMode.DEMO:
        market_limit = min(settings.demo_max_markets, settings.max_tracked_markets)
        return PipelinePlan(
            mode=mode,
            limits=PipelineLimits(
                market_limit=market_limit,
                tracked_market_limit=market_limit,
                snapshot_history_limit=min(
                    settings.demo_snapshot_history_limit,
                    DEFAULT_SNAPSHOT_HISTORY_LIMIT,
                ),
                evidence_limit=min(settings.demo_evidence_limit, DEFAULT_EVIDENCE_LIMIT),
                trade_limit=min(settings.demo_trade_limit, DEFAULT_TRADE_FETCH_LIMIT),
                feed_items_per_source=settings.demo_feed_items_per_source,
            ),
            run_ingest=True,
            run_scenarios=True,
            allow_partial_failure=True,
        )

    return PipelinePlan(
        mode=mode,
        limits=PipelineLimits(
            market_limit=settings.max_tracked_markets,
            tracked_market_limit=settings.max_tracked_markets,
            snapshot_history_limit=DEFAULT_SNAPSHOT_HISTORY_LIMIT,
            evidence_limit=DEFAULT_EVIDENCE_LIMIT,
            trade_limit=DEFAULT_TRADE_FETCH_LIMIT,
            feed_items_per_source=DEFAULT_FEED_ITEMS_PER_SOURCE,
        ),
        run_ingest=mode != PipelineMode.BACKFILL,
        run_scenarios=True,
        allow_partial_failure=mode != PipelineMode.DAILY,
    )


class PipelineStageError(RuntimeError):
    def __init__(self, result: PipelineStageResult) -> None:
        super().__init__(f"Pipeline stage failed: {result.name}")
        self.result = result


async def _run_stage(
    *,
    name: str,
    runner: Callable[[], Awaitable[dict[str, object]]],
) -> PipelineStageResult:
    started_at = datetime.now(UTC).replace(microsecond=0)
    try:
        details = await runner()
    except Exception as exc:
        completed_at = datetime.now(UTC).replace(microsecond=0)
        result = PipelineStageResult(
            name=name,
            status=PipelineStageStatus.FAILED,
            started_at=started_at,
            completed_at=completed_at,
            duration_seconds=round((completed_at - started_at).total_seconds(), 3),
            details={"error": str(exc)},
        )
        raise PipelineStageError(result) from exc

    completed_at = datetime.now(UTC).replace(microsecond=0)
    if not isinstance(details, dict):
        details = {"result": details}
    return PipelineStageResult(
        name=name,
        status=PipelineStageStatus.COMPLETED,
        started_at=started_at,
        completed_at=completed_at,
        duration_seconds=round((completed_at - started_at).total_seconds(), 3),
        details=details,
    )


async def _run_market_ingest_stage(settings: Settings, limits: PipelineLimits) -> dict[str, object]:
    async with PolymarketGammaClient(settings=settings) as client:
        fetched_count, stored_count = await fetch_and_store_markets(
            client=client,
            limit=limits.market_limit,
        )
    return {
        "fetched_count": fetched_count,
        "stored_count": stored_count,
        "limit": limits.market_limit,
    }


async def _run_snapshot_stage(settings: Settings, limits: PipelineLimits) -> dict[str, object]:
    async with PolymarketClobClient(settings=settings) as client:
        market_count, stored_count, skipped_count = await fetch_and_store_snapshots(
            client=client,
            limit=limits.tracked_market_limit,
        )
    return {
        "market_count": market_count,
        "stored_count": stored_count,
        "skipped_count": skipped_count,
        "limit": limits.tracked_market_limit,
    }


async def _run_evidence_stage(
    settings: Settings,
    limits: PipelineLimits,
    semantic_index: SemanticEvidenceIndex,
) -> dict[str, object]:
    async with RssFeedClient() as rss_client:
        if settings.fred_api_key:
            async with FredClient(settings=settings) as fred_client:
                tracked_count, rss_count, fred_count, stored_count = await fetch_and_store_evidence(
                    rss_client=rss_client,
                    fred_client=fred_client,
                    semantic_index=semantic_index,
                    limit_per_source=limits.feed_items_per_source,
                    tracked_market_limit=limits.tracked_market_limit,
                )
        else:
            tracked_count, rss_count, fred_count, stored_count = await fetch_and_store_evidence(
                rss_client=rss_client,
                fred_client=None,
                semantic_index=semantic_index,
                limit_per_source=limits.feed_items_per_source,
                tracked_market_limit=limits.tracked_market_limit,
            )
    return {
        "tracked_market_count": tracked_count,
        "rss_candidate_count": rss_count,
        "fred_candidate_count": fred_count,
        "stored_count": stored_count,
        "limit_per_source": limits.feed_items_per_source,
        "tracked_market_limit": limits.tracked_market_limit,
    }


async def _run_scenario_stage(
    settings: Settings,
    limits: PipelineLimits,
    scenario_engine: ScenarioEngine,
) -> dict[str, object]:
    async with PolymarketDataClient(settings=settings) as trades_client:
        market_count, stored_count, skipped_count = await fetch_and_store_scenarios(
            trades_client=trades_client,
            scenario_engine=scenario_engine,
            history_limit=limits.snapshot_history_limit,
            evidence_limit=limits.evidence_limit,
            trade_limit=limits.trade_limit,
            tracked_market_limit=limits.tracked_market_limit,
        )
    return {
        "market_count": market_count,
        "stored_count": stored_count,
        "skipped_count": skipped_count,
        "history_limit": limits.snapshot_history_limit,
        "evidence_limit": limits.evidence_limit,
        "trade_limit": limits.trade_limit,
        "tracked_market_limit": limits.tracked_market_limit,
    }


def _build_pipeline_summary(stage_results: list[PipelineStageResult]) -> dict[str, object]:
    return {
        "stage_count": len(stage_results),
        "completed_stages": [
            stage.name for stage in stage_results if stage.status == PipelineStageStatus.COMPLETED
        ],
        "failed_stages": [
            stage.name for stage in stage_results if stage.status == PipelineStageStatus.FAILED
        ],
    }


async def run_pipeline(
    *,
    mode: PipelineMode = PipelineMode.DAILY,
    scenario_engine: ScenarioEngine | None = None,
    manifest_directory: str | Path | None = None,
) -> PipelineRunManifest:
    settings = get_settings()
    logger = get_logger(job="pipeline", mode=mode)
    plan = resolve_pipeline_plan(settings, mode)
    engine: ScenarioEngine | None = scenario_engine
    semantic_index: SemanticEvidenceIndex | None = (
        SemanticEvidenceIndex() if plan.run_ingest else None
    )
    started_at = datetime.now(UTC).replace(microsecond=0)
    run_id = new_run_id()
    stage_results: list[PipelineStageResult] = []

    async def _append_stage(name: str, runner: Callable[[], Awaitable[dict[str, object]]]) -> bool:
        try:
            result = await _run_stage(name=name, runner=runner)
        except PipelineStageError as exc:
            stage_results.append(exc.result)
            logger.warning(
                "pipeline_stage_failed",
                stage=name,
                status=exc.result.status,
                duration_seconds=exc.result.duration_seconds,
                partial_failure=plan.allow_partial_failure,
            )
            if not plan.allow_partial_failure or name == "init_db":
                raise
            return False

        stage_results.append(result)
        logger.info(
            "pipeline_stage_completed",
            stage=name,
            status=result.status,
            duration_seconds=result.duration_seconds,
        )
        return True

    try:
        await _append_stage("init_db", lambda: _run_init_db_stage(settings))
        if plan.run_ingest:
            if semantic_index is None:
                semantic_index = SemanticEvidenceIndex()
            assert semantic_index is not None
            await _append_stage(
                "fetch_markets",
                lambda: _run_market_ingest_stage(settings, plan.limits),
            )
            await _append_stage(
                "fetch_snapshots",
                lambda: _run_snapshot_stage(settings, plan.limits),
            )
            await _append_stage(
                "fetch_evidence",
                lambda: _run_evidence_stage(settings, plan.limits, semantic_index),
            )
        if plan.run_scenarios:
            if engine is None:
                engine = ScenarioEngine()
            assert engine is not None
            await _append_stage(
                "run_scenarios",
                lambda: _run_scenario_stage(settings, plan.limits, engine),
            )
    except PipelineStageError:
        completed_at = datetime.now(UTC).replace(microsecond=0)
        manifest = PipelineRunManifest(
            run_id=run_id,
            mode=mode,
            started_at=started_at,
            completed_at=completed_at,
            settings_snapshot=_build_settings_snapshot(settings),
            stage_results=stage_results,
            summary=_build_pipeline_summary(stage_results),
        )
        directory = manifest_directory or settings.pipeline_manifest_directory
        path = write_manifest(manifest, directory)
        manifest.manifest_path = str(path)
        logger.error(
            "pipeline_failed",
            run_id=run_id,
            manifest_path=str(path),
        )
        raise

    completed_at = datetime.now(UTC).replace(microsecond=0)
    manifest = PipelineRunManifest(
        run_id=run_id,
        mode=mode,
        started_at=started_at,
        completed_at=completed_at,
        settings_snapshot=_build_settings_snapshot(settings),
        stage_results=stage_results,
        summary=_build_pipeline_summary(stage_results),
    )
    directory = manifest_directory or settings.pipeline_manifest_directory
    path = write_manifest(manifest, directory)
    manifest.manifest_path = str(path)
    logger.info(
        "pipeline_completed",
        run_id=run_id,
        manifest_path=str(path),
        stage_count=len(stage_results),
    )
    return manifest


async def _run_init_db_stage(settings: Settings) -> dict[str, object]:
    del settings
    await init_db()
    return {"status": "initialized"}


def load_pipeline_status(manifest_directory: str | Path | None = None) -> dict[str, object]:
    settings = get_settings()
    directory = manifest_directory or settings.pipeline_manifest_directory
    report = build_status_report(directory)
    latest_manifest = (
        report.latest_manifest.model_dump(mode="json") if report.latest_manifest else None
    )
    return {
        "manifest_directory": report.manifest_directory,
        "manifest_count": report.manifest_count,
        "latest_manifest": latest_manifest,
    }
