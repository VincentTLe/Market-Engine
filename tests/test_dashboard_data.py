from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.dashboard.data import (
    database_path,
    load_daily_logs,
    load_evidence_by_ids,
    load_families,
    load_latest_scenario_run,
    load_markets,
    load_scenario_runs,
)


def _seed_db(db_path: Path) -> None:
    connection = sqlite3.connect(db_path)
    try:
        connection.executescript(
            """
            CREATE TABLE markets (
                id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                slug TEXT,
                family TEXT NOT NULL,
                created_at TEXT,
                updated_at TEXT
            );

            CREATE TABLE scenario_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                market_id TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                run_type TEXT NOT NULL,
                engine_probability REAL NOT NULL,
                market_probability REAL,
                delta REAL,
                confidence_band TEXT NOT NULL,
                flow_context TEXT,
                scenario_json TEXT NOT NULL,
                trace_json TEXT NOT NULL,
                models_used TEXT,
                created_at TEXT
            );

            CREATE TABLE daily_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                market_id TEXT NOT NULL,
                date TEXT NOT NULL,
                p_market REAL NOT NULL,
                p_engine REAL NOT NULL,
                delta REAL NOT NULL,
                top_evidence_json TEXT NOT NULL,
                scenario_summary TEXT NOT NULL
            );

            CREATE TABLE evidence_items (
                candidate_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                source TEXT NOT NULL,
                summary TEXT,
                published_at TEXT,
                authority_score REAL,
                url TEXT
            );
            """
        )
        connection.execute(
            (
                "INSERT INTO markets "
                "(id, question, slug, family, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)"
            ),
            (
                "m1",
                "Will CPI print below expectations?",
                "cpi-below",
                "US_MACRO",
                "2026-03-18",
                "2026-03-19",
            ),
        )
        connection.execute(
            (
                "INSERT INTO scenario_runs "
                "(market_id, observed_at, run_type, engine_probability, "
                "market_probability, delta, confidence_band, flow_context, "
                "scenario_json, trace_json, models_used, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)"
            ),
            (
                "m1",
                "2026-03-19T10:00:00Z",
                "normal",
                0.61,
                0.58,
                0.03,
                "medium",
                "Flow leans informed.",
                json.dumps([{"name": "Base", "p": 0.5, "description": "Base"}]),
                json.dumps(
                    {
                        "evidence": {"ranked_evidence_ids": ["ev-1"]},
                        "counterfactual_override": None,
                    }
                ),
                json.dumps({"spec": "fake:model"}),
                "2026-03-19T10:01:00Z",
            ),
        )
        connection.execute(
            (
                "INSERT INTO daily_logs "
                "(market_id, date, p_market, p_engine, delta, "
                "top_evidence_json, scenario_summary) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)"
            ),
            (
                "m1",
                "2026-03-19",
                0.58,
                0.61,
                0.03,
                json.dumps(["CPI release due Friday"]),
                "YES case slightly stronger.",
            ),
        )
        connection.execute(
            (
                "INSERT INTO evidence_items "
                "(candidate_id, title, source, summary, published_at, "
                "authority_score, url) VALUES (?, ?, ?, ?, ?, ?, ?)"
            ),
            (
                "ev-1",
                "CPI release due Friday",
                "bls_cpi",
                "Softer rents may pull CPI down.",
                "2026-03-19T04:00:00Z",
                0.95,
                "https://example.com/cpi",
            ),
        )
        connection.commit()
    finally:
        connection.close()


def test_dashboard_data_loads_core_artifacts(tmp_path: Path) -> None:
    db_path = tmp_path / "dashboard.db"
    _seed_db(db_path)

    assert database_path(db_path) == db_path.resolve()
    assert load_families(db_path) == ["US_MACRO"]

    markets = load_markets(db_path)
    assert len(markets) == 1
    assert markets[0]["question"] == "Will CPI print below expectations?"

    runs = load_scenario_runs(db_path, market_id="m1")
    assert len(runs) == 1
    assert runs[0]["trace_json"]["evidence"]["ranked_evidence_ids"] == ["ev-1"]

    latest = load_latest_scenario_run(db_path, market_id="m1")
    assert latest is not None
    assert latest["confidence_band"] == "medium"

    daily_logs = load_daily_logs(db_path, market_id="m1")
    assert len(daily_logs) == 1
    assert daily_logs[0]["top_evidence_json"] == ["CPI release due Friday"]

    evidence_rows = load_evidence_by_ids(db_path, ["ev-1", "ev-missing"])
    assert len(evidence_rows) == 1
    assert evidence_rows[0]["title"] == "CPI release due Friday"
