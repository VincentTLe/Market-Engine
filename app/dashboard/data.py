from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.core.config import get_settings
from app.jobs.manifest import build_status_report

_JSON_COLUMNS = {"models_used", "source_metadata"}
_ID_COLUMN_CANDIDATES = ("evidence_id", "candidate_id", "id")


def database_path(database_url_or_path: str | Path | None = None) -> Path:
    if database_url_or_path is None:
        database_url_or_path = get_settings().database_url
    if isinstance(database_url_or_path, Path):
        return database_url_or_path.expanduser().resolve()

    for prefix in ("sqlite+aiosqlite:///", "sqlite:///"):
        if database_url_or_path.startswith(prefix):
            raw_path = database_url_or_path.removeprefix(prefix)
            path = Path(raw_path).expanduser()
            return path if path.is_absolute() else (Path.cwd() / path).resolve()

    raise ValueError(f"Unsupported database url: {database_url_or_path!r}")


def connect(database_url_or_path: str | Path | None = None) -> sqlite3.Connection:
    connection = sqlite3.connect(database_path(database_url_or_path))
    connection.row_factory = sqlite3.Row
    return connection


def table_columns(connection: sqlite3.Connection, table_name: str) -> list[str]:
    return [str(row[1]) for row in connection.execute(f"PRAGMA table_info({table_name})")]


def _maybe_json(column_name: str, value: Any) -> Any:
    if value is None:
        return None
    if not isinstance(value, str):
        return value
    if not (column_name.endswith("_json") or column_name in _JSON_COLUMNS):
        return value
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return value


def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    return {key: _maybe_json(key, value) for key, value in data.items()}


def preferred_column(columns: list[str], candidates: tuple[str, ...]) -> str | None:
    for candidate in candidates:
        if candidate in columns:
            return candidate
    return None


def count_rows(database_url_or_path: str | Path | None, table_name: str) -> int:
    with connect(database_url_or_path) as connection:
        try:
            row = connection.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
        except sqlite3.OperationalError:
            return 0
    return int(row[0]) if row is not None else 0


def load_families(database_url_or_path: str | Path | None = None) -> list[str]:
    with connect(database_url_or_path) as connection:
        columns = table_columns(connection, "markets")
        family_column = preferred_column(columns, ("family", "market_family"))
        if family_column is None:
            return []
        query = f"SELECT DISTINCT {family_column} FROM markets ORDER BY {family_column}"
        return [
            str(row[0])
            for row in connection.execute(query)
            if row[0] not in {None, ""}
        ]


def load_markets(
    database_url_or_path: str | Path | None = None,
    *,
    families: list[str] | None = None,
    active: bool | None = None,
    search: str | None = None,
) -> list[dict[str, Any]]:
    with connect(database_url_or_path) as connection:
        columns = table_columns(connection, "markets")
        family_column = preferred_column(columns, ("family", "market_family"))
        active_column = "is_active" if "is_active" in columns else None
        order_column = preferred_column(columns, ("updated_at", "created_at", "id"))
        query = "SELECT * FROM markets"
        clauses: list[str] = []
        params: list[Any] = []
        if families and family_column is not None:
            placeholders = ", ".join("?" for _ in families)
            clauses.append(f"{family_column} IN ({placeholders})")
            params.extend(families)
        if active is not None and active_column is not None:
            clauses.append(f"{active_column} = ?")
            params.append(int(active))
        if search:
            pattern = f"%{search.strip()}%"
            clauses.append("(question LIKE ? OR slug LIKE ?)")
            params.extend([pattern, pattern])
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        if order_column is not None:
            query += f" ORDER BY {order_column} DESC"
        rows = [row_to_dict(row) for row in connection.execute(query, params)]
        return rows


def load_scenario_runs(
    database_url_or_path: str | Path | None = None,
    *,
    market_id: str | None = None,
    run_type: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    with connect(database_url_or_path) as connection:
        columns = table_columns(connection, "scenario_runs")
        order_column = preferred_column(columns, ("observed_at", "created_at", "id"))
        clauses: list[str] = []
        params: list[Any] = []
        if market_id is not None and "market_id" in columns:
            clauses.append("market_id = ?")
            params.append(market_id)
        if run_type is not None and "run_type" in columns:
            clauses.append("run_type = ?")
            params.append(run_type)
        query = "SELECT * FROM scenario_runs"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        if order_column is not None:
            query += f" ORDER BY {order_column} DESC"
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        return [row_to_dict(row) for row in connection.execute(query, params)]


def load_latest_scenario_run(
    database_url_or_path: str | Path | None = None,
    *,
    market_id: str,
) -> dict[str, Any] | None:
    runs = load_scenario_runs(database_url_or_path, market_id=market_id, limit=1)
    return runs[0] if runs else None


def load_daily_logs(
    database_url_or_path: str | Path | None = None,
    *,
    market_id: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    with connect(database_url_or_path) as connection:
        columns = table_columns(connection, "daily_logs")
        order_column = preferred_column(columns, ("date", "log_date", "created_at", "id"))
        clauses: list[str] = []
        params: list[Any] = []
        if market_id is not None and "market_id" in columns:
            clauses.append("market_id = ?")
            params.append(market_id)
        query = "SELECT * FROM daily_logs"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        if order_column is not None:
            query += f" ORDER BY {order_column} DESC"
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        return [row_to_dict(row) for row in connection.execute(query, params)]


def load_market_snapshots(
    database_url_or_path: str | Path | None = None,
    *,
    market_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    with connect(database_url_or_path) as connection:
        columns = table_columns(connection, "market_snapshots")
        order_column = preferred_column(columns, ("observed_at", "created_at", "id"))
        query = "SELECT * FROM market_snapshots WHERE market_id = ?"
        params: list[Any] = [market_id]
        if order_column is not None:
            query += f" ORDER BY {order_column} DESC"
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        return [row_to_dict(row) for row in connection.execute(query, params)]


def load_flow_signals(
    database_url_or_path: str | Path | None = None,
    *,
    market_id: str,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    with connect(database_url_or_path) as connection:
        columns = table_columns(connection, "flow_signals")
        order_column = preferred_column(columns, ("observed_at", "created_at", "id"))
        query = "SELECT * FROM flow_signals WHERE market_id = ?"
        params: list[Any] = [market_id]
        if order_column is not None:
            query += f" ORDER BY {order_column} DESC"
        if limit is not None:
            query += f" LIMIT {int(limit)}"
        return [row_to_dict(row) for row in connection.execute(query, params)]


def load_pipeline_report(manifest_directory: str | Path | None = None) -> dict[str, Any]:
    settings = get_settings()
    directory = manifest_directory or settings.pipeline_manifest_directory
    report = build_status_report(directory)
    payload = report.model_dump(mode="json")
    latest_manifest = payload.get("latest_manifest")
    if isinstance(latest_manifest, dict):
        latest_manifest["stage_results"] = latest_manifest.get("stage_results", [])
    return payload


def load_evidence_by_ids(
    database_url_or_path: str | Path | None,
    evidence_ids: list[str],
) -> list[dict[str, Any]]:
    unique_ids = [evidence_id for evidence_id in dict.fromkeys(evidence_ids) if evidence_id]
    if not unique_ids:
        return []

    with connect(database_url_or_path) as connection:
        columns = table_columns(connection, "evidence_items")
        id_column = preferred_column(columns, _ID_COLUMN_CANDIDATES)
        if id_column is None:
            return []
        placeholders = ", ".join("?" for _ in unique_ids)
        query = f"SELECT * FROM evidence_items WHERE {id_column} IN ({placeholders})"
        fetched_rows = [row_to_dict(row) for row in connection.execute(query, unique_ids)]

    rows_by_id = {
        str(row.get(id_column)): row
        for row in fetched_rows
        if row.get(id_column) is not None
    }
    return [rows_by_id[evidence_id] for evidence_id in unique_ids if evidence_id in rows_by_id]
