from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.db import session as db_session
from app.db.models import DailyLogRecord, FlowSignalRecord, MarketSnapshot, ScenarioRunRecord
from app.ingest.evidence_store import upsert_evidence_candidates
from app.ingest.polymarket.normalize import normalize_market
from app.ingest.polymarket.schemas import DataTradePayload, GammaMarketPayload
from app.ingest.polymarket.store import upsert_markets
from app.ingest.types import EvidenceCandidate
from app.jobs.run_scenarios import fetch_and_store_scenarios
from app.scenario.engine import ScenarioEngine
from tests.scenario_fakes import FakeScenarioRouter


class StubTradesClient:
    async def list_trades(
        self,
        *,
        condition_ids: Sequence[str] | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> list[DataTradePayload]:
        assert condition_ids == ["0x" + ("1" * 64)]
        assert limit == 50
        assert offset == 0
        return [
            DataTradePayload.model_validate(
                {
                    "proxyWallet": "0x" + ("a" * 40),
                    "side": "BUY",
                    "asset": "100",
                    "conditionId": "0x" + ("1" * 64),
                    "size": 1200,
                    "price": 0.61,
                    "timestamp": int(datetime.now(UTC).timestamp()),
                    "title": "Will CPI come in below expectations this month?",
                    "slug": "cpi-below-expectations",
                    "outcome": "Yes",
                    "transactionHash": "0x" + ("b" * 64),
                }
            ),
            DataTradePayload.model_validate(
                {
                    "proxyWallet": "0x" + ("c" * 40),
                    "side": "BUY",
                    "asset": "100",
                    "conditionId": "0x" + ("1" * 64),
                    "size": 900,
                    "price": 0.60,
                    "timestamp": int(datetime.now(UTC).timestamp()),
                    "title": "Will CPI come in below expectations this month?",
                    "slug": "cpi-below-expectations",
                    "outcome": "Yes",
                    "transactionHash": "0x" + ("d" * 64),
                }
            ),
        ]


def _snapshot_payload(
    *,
    observed_at: datetime,
    best_bid: float,
    best_ask: float,
    volume_24h: float,
) -> dict[str, object]:
    return {
        "market": "0x" + ("1" * 64),
        "asset_id": "100",
        "observed_at": observed_at.isoformat(),
        "bids": [
            {"price": best_bid, "size": 120.0},
            {"price": round(best_bid - 0.01, 3), "size": 90.0},
        ],
        "asks": [
            {"price": best_ask, "size": 100.0},
            {"price": round(best_ask + 0.01, 3), "size": 80.0},
        ],
        "volume_24h": volume_24h,
    }


@pytest.mark.asyncio
async def test_run_scenarios_persists_flow_scenario_and_daily_log(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "scenario.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()
    await db_session.dispose_engine()
    await db_session.init_db()

    now = datetime.now(UTC).replace(microsecond=0)
    market_payload = {
        "id": "m1",
        "question": "Will CPI come in below expectations this month?",
        "conditionId": "0x" + ("1" * 64),
        "slug": "cpi-below-expectations",
        "description": "Macro binary market",
        "outcomes": "[\"Yes\", \"No\"]",
        "outcomePrices": "[\"0.60\", \"0.40\"]",
        "clobTokenIds": "[\"100\", \"200\"]",
        "active": True,
        "closed": False,
        "enableOrderBook": True,
        "acceptingOrders": True,
    }

    try:
        market = normalize_market(GammaMarketPayload.model_validate(market_payload))
        async with db_session.session_scope() as session:
            await upsert_markets(session, [market])
            session.add_all(
                [
                    MarketSnapshot(
                        market_id="m1",
                        observed_at=now - timedelta(hours=3),
                        yes_price=0.555,
                        no_price=0.445,
                        best_bid=0.53,
                        best_ask=0.58,
                        spread_bps=0.0,
                        volume_24h=1000,
                        orderbook_json=_snapshot_payload(
                            observed_at=now - timedelta(hours=3),
                            best_bid=0.53,
                            best_ask=0.58,
                            volume_24h=1000,
                        ),
                    ),
                    MarketSnapshot(
                        market_id="m1",
                        observed_at=now - timedelta(hours=2),
                        yes_price=0.565,
                        no_price=0.435,
                        best_bid=0.54,
                        best_ask=0.59,
                        spread_bps=0.0,
                        volume_24h=1900,
                        orderbook_json=_snapshot_payload(
                            observed_at=now - timedelta(hours=2),
                            best_bid=0.54,
                            best_ask=0.59,
                            volume_24h=1900,
                        ),
                    ),
                    MarketSnapshot(
                        market_id="m1",
                        observed_at=now,
                        yes_price=0.605,
                        no_price=0.395,
                        best_bid=0.60,
                        best_ask=0.61,
                        spread_bps=0.0,
                        volume_24h=5200,
                        orderbook_json=_snapshot_payload(
                            observed_at=now,
                            best_bid=0.60,
                            best_ask=0.61,
                            volume_24h=5200,
                        ),
                    ),
                ]
            )
            await upsert_evidence_candidates(
                session,
                [
                    EvidenceCandidate(
                        candidate_id="ev-cpi",
                        source="bls_cpi",
                        title="CPI release due Friday",
                        url="https://example.com/cpi",
                        summary="CPI could beat lower on softer rent prints.",
                        published_at=now - timedelta(hours=4),
                        authority_score=0.9,
                        market_families=["us_macro"],
                        keywords=["cpi", "inflation"],
                    ),
                    EvidenceCandidate(
                        candidate_id="ev-jobs",
                        source="bls_employment",
                        title="Payroll growth stays strong",
                        url="https://example.com/jobs",
                        summary="Jobs data remains firm ahead of the next release.",
                        published_at=now - timedelta(hours=2),
                        authority_score=0.8,
                        market_families=["us_macro"],
                        keywords=["jobs", "payrolls"],
                    ),
                ],
            )

        market_count, stored_count, skipped_count = await fetch_and_store_scenarios(
            trades_client=StubTradesClient(),
            scenario_engine=ScenarioEngine(router=FakeScenarioRouter()),
        )

        assert market_count == 1
        assert stored_count == 1
        assert skipped_count == 0

        async with db_session.session_scope() as session:
            flow_signals = (await session.execute(select(FlowSignalRecord))).scalars().all()
            scenario_runs = (await session.execute(select(ScenarioRunRecord))).scalars().all()
            daily_logs = (await session.execute(select(DailyLogRecord))).scalars().all()

        assert len(flow_signals) == 1
        assert flow_signals[0].information_arrival is True
        assert len(scenario_runs) == 1
        assert scenario_runs[0].market_probability == pytest.approx(0.605)
        assert len(daily_logs) == 1
        assert daily_logs[0].top_evidence_json[0] == "CPI release due Friday"
    finally:
        await db_session.dispose_engine()
        get_settings.cache_clear()
