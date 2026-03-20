from __future__ import annotations

import asyncio

from app.core.logging import get_logger
from app.db.session import init_db


async def _async_main() -> None:
    logger = get_logger(job="init_db")
    await init_db()
    logger.info("db_initialized")


def main() -> None:
    asyncio.run(_async_main())


if __name__ == "__main__":
    main()
