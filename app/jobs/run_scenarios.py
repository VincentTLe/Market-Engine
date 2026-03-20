from __future__ import annotations

import asyncio

from app.core.config import get_settings
from app.core.logging import get_logger
from app.db.session import init_db, session_scope
from app.ingest.evidence_store import load_relevant_evidence
from app.ingest.polymarket.client import PolymarketDataClient
from app.ingest.polymarket.store import load_tracked_markets
from app.ingest.polymarket.types import MarketFamilyName
from app.jobs.scenario_runtime import (
    DAILY_LOG_TOP_EVIDENCE_LIMIT,
    DEFAULT_EVIDENCE_LIMIT,
    DEFAULT_SNAPSHOT_HISTORY_LIMIT,
    DEFAULT_TRADE_FETCH_LIMIT,
    SupportsTradeFetch,
    fetch_recent_trades,
    run_market_scenario,
    summarize_scenario_output,
)
from app.jobs.scenario_store import (
    create_flow_signal_record,
    create_scenario_run_record,
    load_latest_snapshot,
    load_snapshot_history,
    upsert_daily_log_record,
)
from app.scenario.engine import ScenarioEngine

TARGET_MARKET_FAMILIES: tuple[MarketFamilyName, ...] = ("us_macro", "crypto", "ai_megacap")


async def fetch_and_store_scenarios(
    *,
    trades_client: SupportsTradeFetch,
    scenario_engine: ScenarioEngine | None = None,
    history_limit: int = DEFAULT_SNAPSHOT_HISTORY_LIMIT,
    evidence_limit: int = DEFAULT_EVIDENCE_LIMIT,
    trade_limit: int = DEFAULT_TRADE_FETCH_LIMIT,
    tracked_market_limit: int | None = None,
    market_families: tuple[MarketFamilyName, ...] | None = None,
) -> tuple[int, int, int]:
    settings = get_settings()
    engine = scenario_engine or ScenarioEngine()
    logger = get_logger(job="run_scenarios")
    market_limit = tracked_market_limit or settings.max_tracked_markets
    families = market_families or TARGET_MARKET_FAMILIES

    async with session_scope() as session:
        tracked_markets = await load_tracked_markets(
            session,
            limit=market_limit,
            market_families=families,
        )

    stored_count = 0
    skipped_count = 0
    for market in tracked_markets:
        family_config = settings.family_config.get(market.market_family)
        if family_config is None:
            skipped_count += 1
            logger.warning(
                "scenario_market_skipped",
                market_id=market.id,
                reason="unknown_market_family",
                market_family=market.market_family,
            )
            continue

        async with session_scope() as session:
            latest_snapshot = await load_latest_snapshot(session, market_id=market.id)
            if latest_snapshot is None:
                skipped_count += 1
                logger.warning(
                    "scenario_market_skipped",
                    market_id=market.id,
                    reason="missing_snapshot",
                )
                continue
            history_snapshots = await load_snapshot_history(
                session,
                market_id=market.id,
                before_observed_at=latest_snapshot.observed_at,
                limit=history_limit,
            )
            evidence_items = await load_relevant_evidence(
                session,
                market=market,
                limit=evidence_limit,
            )

        try:
            trades = await fetch_recent_trades(
                trades_client,
                market=market,
                limit=trade_limit,
            )
            artifacts = await run_market_scenario(
                market=market,
                latest_snapshot=latest_snapshot,
                history_snapshots=history_snapshots,
                trades=trades,
                evidence_items=evidence_items,
                family_config=family_config,
                scenario_engine=engine,
            )
        except Exception as exc:
            skipped_count += 1
            logger.warning(
                "scenario_market_failed",
                market_id=market.id,
                error=str(exc),
            )
            continue

        async with session_scope() as session:
            await create_flow_signal_record(
                session,
                flow_signal=artifacts.flow_signal,
                snapshot_id=artifacts.snapshot_id,
            )
            await create_scenario_run_record(
                session,
                scenario=artifacts.scenario,
                observed_at=artifacts.observed_at,
            )
            await upsert_daily_log_record(
                session,
                market_id=artifacts.market.id,
                log_date=artifacts.observed_at.date(),
                p_market=artifacts.market_probability,
                p_engine=artifacts.scenario.engine_probability,
                delta=artifacts.scenario.delta or 0.0,
                flow_signal=artifacts.flow_signal,
                top_evidence=[
                    item.title
                    for item in artifacts.world_state.evidence[:DAILY_LOG_TOP_EVIDENCE_LIMIT]
                ],
                scenario_summary=summarize_scenario_output(artifacts.scenario),
            )

        stored_count += 1
        logger.info(
            "scenario_market_completed",
            market_id=artifacts.market.id,
            engine_probability=artifacts.scenario.engine_probability,
            market_probability=artifacts.market_probability,
            delta=artifacts.scenario.delta,
            evidence_count=len(artifacts.world_state.evidence),
        )

    return len(tracked_markets), stored_count, skipped_count


async def main() -> None:
    logger = get_logger(job="run_scenarios")
    await init_db()
    async with PolymarketDataClient() as trades_client:
        market_count, stored_count, skipped_count = await fetch_and_store_scenarios(
            trades_client=trades_client,
        )

    logger.info(
        "scenario_batch_completed",
        market_count=market_count,
        stored_count=stored_count,
        skipped_count=skipped_count,
    )


if __name__ == "__main__":
    asyncio.run(main())
