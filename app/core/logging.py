from __future__ import annotations

import logging
from typing import cast

import structlog

from app.core.config import get_settings

_CONFIGURED = False


def configure_logging(level: str | None = None) -> None:
    global _CONFIGURED
    if _CONFIGURED:
        return

    log_level = (level or get_settings().log_level).upper()
    logging.basicConfig(level=log_level, format="%(message)s")

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.TimeStamper(fmt="iso", utc=False),
            structlog.stdlib.add_log_level,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.stdlib.BoundLogger,
        logger_factory=structlog.stdlib.LoggerFactory(),
        cache_logger_on_first_use=True,
    )
    _CONFIGURED = True


def get_logger(**bound_values: object) -> structlog.stdlib.BoundLogger:
    configure_logging()
    logger = cast(
        structlog.stdlib.BoundLogger,
        structlog.get_logger("market_scenario_engine"),
    )
    if not bound_values:
        return logger
    return logger.bind(**bound_values)
