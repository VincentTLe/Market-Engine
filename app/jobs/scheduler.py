from __future__ import annotations

import asyncio

from apscheduler.schedulers.asyncio import AsyncIOScheduler  # type: ignore[import-untyped]

from app.core.config import get_settings
from app.core.logging import configure_logging, get_logger
from app.db.session import init_db
from app.jobs.manifest import PipelineMode
from app.jobs.pipeline import run_pipeline


def build_scheduler() -> AsyncIOScheduler:
    settings = get_settings()
    scheduler = AsyncIOScheduler()
    scheduler.add_job(
        run_pipeline,
        kwargs={"mode": PipelineMode.DAILY},
        trigger="interval",
        minutes=settings.fetch_interval_minutes,
        id="daily_pipeline",
        coalesce=True,
        max_instances=1,
        replace_existing=True,
    )
    return scheduler


async def main() -> None:
    configure_logging()
    logger = get_logger(job="scheduler")
    await init_db()
    scheduler = build_scheduler()
    scheduler.start()
    logger.info("scheduler_started", fetch_interval_minutes=get_settings().fetch_interval_minutes)
    try:
        await asyncio.Event().wait()
    finally:
        scheduler.shutdown(wait=False)


if __name__ == "__main__":
    asyncio.run(main())
