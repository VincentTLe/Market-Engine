from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.api.app import create_app
from app.core.config import get_settings
from app.db import session as db_session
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
from app.scenario.engine import ScenarioEngine
from tests.scenario_fakes import FakeScenarioRouter


async def _seed_catalog() -> None:
    now = datetime.now(UTC).replace(microsecond=0)
    async with db_session.session_scope() as session:
        session.add_all(
            [
                Market(
                    id="m1",
                    slug="cpi-below",
                    question="Will CPI come in below expectations this month?",
                    resolution_criteria="CPI below consensus",
                    family=MarketFamily.US_MACRO,
                    is_active=True,
                    source_metadata={"family": "us_macro"},
                ),
                Market(
                    id="m2",
                    slug="btc-above",
                    question="Will Bitcoin trade above $100k this quarter?",
                    resolution_criteria="BTC closes above 100k",
                    family=MarketFamily.CRYPTO,
                    is_active=False,
                    source_metadata={"family": "crypto"},
                ),
            ]
        )
        session.add_all(
            [
                MarketSnapshot(
                    market_id="m1",
                    observed_at=now - timedelta(hours=2),
                    yes_price=0.58,
                    no_price=0.42,
                    best_bid=0.57,
                    best_ask=0.59,
                    spread_bps=20.0,
                    volume_24h=1900,
                    orderbook_json={"bids": [], "asks": []},
                ),
                MarketSnapshot(
                    market_id="m1",
                    observed_at=now,
                    yes_price=0.61,
                    no_price=0.39,
                    best_bid=0.60,
                    best_ask=0.61,
                    spread_bps=10.0,
                    volume_24h=5200,
                    orderbook_json={"bids": [], "asks": []},
                ),
            ]
        )
        session.add_all(
            [
                FlowSignalRecord(
                    market_id="m1",
                    snapshot_id=2,
                    observed_at=now,
                    spread_bps=10.0,
                    bid_ask_imbalance=0.35,
                    large_trade_ratio=0.72,
                    volume_regime="spike",
                    spread_regime="tight",
                    information_arrival=True,
                    flow_narrative="Large YES-side trades are tightening the spread.",
                    diagnostic_json={"note": "seed"},
                ),
            ]
        )
        session.add_all(
            [
                ScenarioRunRecord(
                    market_id="m1",
                    observed_at=now - timedelta(days=1),
                    run_type=RunType.NORMAL,
                    engine_probability=0.59,
                    market_probability=0.58,
                    delta=0.01,
                    confidence_band="medium",
                    flow_context="Earlier flow was mixed.",
                    scenario_json={
                        "scenarios": [
                            {
                                "name": "Base",
                                "p": 0.4,
                                "description": "CPI slightly below consensus.",
                                "triggers": ["Soft shelter print"],
                                "invalidators": ["Energy shock"],
                            }
                        ],
                        "key_unknowns": ["Final shelter pass-through"],
                        "change_my_mind": ["Hot PPI revision"],
                        "evidence_ids_used": ["ev-1"],
                    },
                    critique_json={"missing_evidence": ["FRED nowcast"]},
                    trace_json={
                        "reasoning_summary": "Scenario remained close to market.",
                        "spec": {"normalized_proposition": "US CPI prints below consensus."},
                        "evidence": {"ranked_evidence_ids": ["ev-1"]},
                    },
                    counterfactual_override=None,
                    models_used={"synthesizer": "fake:model"},
                ),
                ScenarioRunRecord(
                    market_id="m1",
                    observed_at=now,
                    run_type=RunType.NORMAL,
                    engine_probability=0.63,
                    market_probability=0.61,
                    delta=0.02,
                    confidence_band="high",
                    flow_context="YES-side flow accelerated.",
                    scenario_json={
                        "scenarios": [
                            {
                                "name": "Base",
                                "p": 0.5,
                                "description": "CPI modestly below consensus.",
                                "triggers": ["Shelter cools"],
                                "invalidators": ["Energy rebounds"],
                            },
                            {
                                "name": "Bull",
                                "p": 0.3,
                                "description": "Disinflation broadens.",
                                "triggers": ["Goods soften"],
                                "invalidators": ["Services reaccelerate"],
                            },
                        ],
                        "key_unknowns": ["Final shelter pass-through"],
                        "change_my_mind": ["Hot PPI revision"],
                        "evidence_ids_used": ["ev-1"],
                    },
                    critique_json={"missing_evidence": ["Cleveland Fed nowcast"]},
                    trace_json={
                        "reasoning_summary": "Flow and evidence both lean softer.",
                        "spec": {"normalized_proposition": "US CPI prints below consensus."},
                        "evidence": {"ranked_evidence_ids": ["ev-1"]},
                    },
                    counterfactual_override=None,
                    models_used={"synthesizer": "fake:model"},
                ),
            ]
        )
        session.add_all(
            [
                DailyLogRecord(
                    market_id="m1",
                    log_date=date(2026, 3, 18),
                    p_market=0.58,
                    p_engine=0.59,
                    delta=0.01,
                    flow_signal_json={"flow": "earlier"},
                    top_evidence_json=["CPI release due Friday"],
                    scenario_summary="Earlier scenario summary.",
                ),
                DailyLogRecord(
                    market_id="m1",
                    log_date=date(2026, 3, 19),
                    p_market=0.61,
                    p_engine=0.63,
                    delta=0.02,
                    flow_signal_json={"flow": "latest"},
                    top_evidence_json=["CPI release due Friday"],
                    scenario_summary="Latest scenario summary.",
                ),
            ]
        )
        session.add(
            EvidenceRecord(
                market_id="m1",
                source="macro_rss",
                title="CPI release due Friday",
                url="https://example.com/cpi",
                published_at=now - timedelta(hours=6),
                summary="Economists expect softer inflation.",
                content=None,
                authority_score=0.9,
                embedding_id="ev-1",
                source_metadata={"family": "us_macro"},
            )
        )


@pytest.mark.asyncio
async def test_catalog_endpoints_expose_list_detail_trace_and_replay(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "api.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()
    await db_session.dispose_engine()
    await db_session.init_db()
    await _seed_catalog()

    try:
        app = create_app(scenario_engine=ScenarioEngine(router=FakeScenarioRouter()))
        with TestClient(app) as client:
            response = client.get("/markets?family=us_macro&search=CPI&active=true")
            assert response.status_code == 200
            body = response.json()
            assert body["total"] == 1
            assert body["items"][0]["market_id"] == "m1"
            assert body["items"][0]["family"] == "us_macro"
            assert body["items"][0]["latest_engine_probability"] == 0.63

            response = client.get("/markets/m1")
            assert response.status_code == 200
            body = response.json()
            assert body["market"]["market_id"] == "m1"
            assert body["counts"]["scenario_runs"] == 2
            assert body["latest_snapshot"]["yes_price"] == 0.61
            assert body["latest_scenario"]["confidence_band"] == "high"
            assert body["latest_daily_log"]["log_date"] == "2026-03-19"

            response = client.get("/markets/m1/scenarios/latest")
            assert response.status_code == 200
            body = response.json()
            assert body["id"] > 0
            assert body["engine_probability"] == 0.63

            response = client.get("/markets/m1/traces/latest")
            assert response.status_code == 200
            body = response.json()
            assert body["scenario_run"]["id"] > 0
            assert body["reasoning_summary"] == "Flow and evidence both lean softer."
            assert body["scenario_tree"][0]["name"] == "Base"

            response = client.get("/markets/m1/daily-logs")
            assert response.status_code == 200
            body = response.json()
            assert body["total"] == 2
            assert body["items"][0]["log_date"] == "2026-03-19"

            response = client.get("/markets/m1/replay")
            assert response.status_code == 200
            body = response.json()
            assert body["market_id"] == "m1"
            assert body["points"][0]["market_family"] == "us_macro"
            assert [point["log_date"] for point in body["points"]] == [
                "2026-03-18",
                "2026-03-19",
            ]
    finally:
        await db_session.dispose_engine()
        get_settings.cache_clear()


@pytest.mark.asyncio
async def test_catalog_endpoints_return_404_for_unknown_market(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "api.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()
    await db_session.dispose_engine()
    await db_session.init_db()

    try:
        app = create_app(scenario_engine=ScenarioEngine(router=FakeScenarioRouter()))
        with TestClient(app) as client:
            response = client.get("/markets/missing")
            assert response.status_code == 404
            assert "not found" in response.json()["detail"]
    finally:
        await db_session.dispose_engine()
        get_settings.cache_clear()
