from __future__ import annotations

from pathlib import Path

import pytest

from app.jobs import pipeline
from app.jobs.manifest import PipelineMode, load_latest_manifest


class _FakeSemanticIndex:
    def __init__(self) -> None:
        self.upserts: list[object] = []


@pytest.mark.asyncio
async def test_run_pipeline_writes_manifest_and_honors_mode_selection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _fake_init_db(settings: object) -> dict[str, object]:
        del settings
        return {"status": "initialized"}

    async def _fake_markets(settings: object, limits: object) -> dict[str, object]:
        del settings, limits
        return {"fetched_count": 2, "stored_count": 2}

    async def _fake_snapshots(settings: object, limits: object) -> dict[str, object]:
        del settings, limits
        return {"market_count": 2, "stored_count": 2, "skipped_count": 0}

    async def _fake_evidence(
        settings: object,
        limits: object,
        semantic_index: object,
    ) -> dict[str, object]:
        del settings, limits, semantic_index
        return {
            "tracked_market_count": 2,
            "rss_candidate_count": 3,
            "fred_candidate_count": 0,
            "stored_count": 3,
        }

    async def _fake_scenarios(
        settings: object,
        limits: object,
        scenario_engine: object,
    ) -> dict[str, object]:
        del settings, limits, scenario_engine
        return {"market_count": 2, "stored_count": 2, "skipped_count": 0}

    monkeypatch.setattr(pipeline, "SemanticEvidenceIndex", _FakeSemanticIndex)
    monkeypatch.setattr(pipeline, "_run_init_db_stage", _fake_init_db)
    monkeypatch.setattr(pipeline, "_run_market_ingest_stage", _fake_markets)
    monkeypatch.setattr(pipeline, "_run_snapshot_stage", _fake_snapshots)
    monkeypatch.setattr(pipeline, "_run_evidence_stage", _fake_evidence)
    monkeypatch.setattr(pipeline, "_run_scenario_stage", _fake_scenarios)

    manifest = await pipeline.run_pipeline(
        mode=PipelineMode.DEMO,
        scenario_engine=pipeline.ScenarioEngine(),
        manifest_directory=tmp_path / "manifests",
    )

    assert [stage.name for stage in manifest.stage_results] == [
        "init_db",
        "fetch_markets",
        "fetch_snapshots",
        "fetch_evidence",
        "run_scenarios",
    ]
    assert manifest.summary["stage_count"] == 5
    assert manifest.manifest_path is not None
    assert Path(manifest.manifest_path).exists()

    latest = load_latest_manifest(tmp_path / "manifests")
    assert latest is not None
    assert latest.mode == PipelineMode.DEMO


def test_resolve_pipeline_plan_uses_demo_limits() -> None:
    settings = pipeline.Settings(
        database_url="sqlite+aiosqlite:///./data/test.db",
        demo_max_markets=3,
        demo_trade_limit=11,
        demo_snapshot_history_limit=2,
        demo_evidence_limit=2,
        demo_feed_items_per_source=4,
    )

    plan = pipeline.resolve_pipeline_plan(settings, PipelineMode.DEMO)

    assert plan.run_ingest is True
    assert plan.run_scenarios is True
    assert plan.limits.market_limit == 3
    assert plan.limits.trade_limit == 11
    assert plan.limits.feed_items_per_source == 4


def test_resolve_pipeline_plan_backfill_skips_ingest() -> None:
    settings = pipeline.Settings(database_url="sqlite+aiosqlite:///./data/test.db")

    plan = pipeline.resolve_pipeline_plan(settings, PipelineMode.BACKFILL)

    assert plan.run_ingest is False
    assert plan.run_scenarios is True
    assert plan.allow_partial_failure is True
    assert plan.limits.market_limit == settings.max_tracked_markets
