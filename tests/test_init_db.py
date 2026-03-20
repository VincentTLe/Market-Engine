import sqlite3
from pathlib import Path

import pytest

from app.core.config import get_settings
from app.db import session as db_session


@pytest.mark.asyncio
async def test_init_db_creates_sqlite_tables(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "mse.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite+aiosqlite:///{db_path.as_posix()}")
    get_settings.cache_clear()
    await db_session.dispose_engine()

    await db_session.init_db()

    assert db_path.exists()
    with sqlite3.connect(db_path) as connection:
        tables = {
            row[0]
            for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        }
    assert {
        "daily_logs",
        "evidence_items",
        "flow_signals",
        "market_snapshots",
        "markets",
        "scenario_runs",
    }.issubset(tables)

    await db_session.dispose_engine()
    get_settings.cache_clear()
