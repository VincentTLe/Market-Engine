from __future__ import annotations

import json
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field


class PipelineMode(StrEnum):
    DAILY = "daily"
    DEMO = "demo"
    BACKFILL = "backfill"


class PipelineStageStatus(StrEnum):
    COMPLETED = "completed"
    SKIPPED = "skipped"
    FAILED = "failed"


class PipelineStageResult(BaseModel):
    name: str
    status: PipelineStageStatus
    started_at: datetime
    completed_at: datetime
    duration_seconds: float = Field(ge=0)
    details: dict[str, object] = Field(default_factory=dict)


class PipelineRunManifest(BaseModel):
    run_id: str
    mode: PipelineMode
    started_at: datetime
    completed_at: datetime
    settings_snapshot: dict[str, object]
    stage_results: list[PipelineStageResult] = Field(default_factory=list)
    summary: dict[str, object] = Field(default_factory=dict)
    manifest_path: str | None = None


class PipelineStatusReport(BaseModel):
    manifest_directory: str
    manifest_count: int
    latest_manifest: PipelineRunManifest | None = None


def new_run_id() -> str:
    return uuid4().hex


def ensure_manifest_directory(directory: str | Path) -> Path:
    path = Path(directory)
    path.mkdir(parents=True, exist_ok=True)
    return path


def manifest_filename(*, mode: PipelineMode, started_at: datetime, run_id: str) -> str:
    safe_started_at = started_at.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"{safe_started_at}_{mode}_{run_id[:8]}.json"


def build_manifest_path(
    directory: str | Path,
    *,
    mode: PipelineMode,
    started_at: datetime,
    run_id: str,
) -> Path:
    return ensure_manifest_directory(directory) / manifest_filename(
        mode=mode,
        started_at=started_at,
        run_id=run_id,
    )


def write_manifest(manifest: PipelineRunManifest, directory: str | Path) -> Path:
    path = build_manifest_path(
        directory,
        mode=manifest.mode,
        started_at=manifest.started_at,
        run_id=manifest.run_id,
    )
    payload = manifest.model_dump(mode="json")
    payload["manifest_path"] = str(path)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    return path


def load_manifest(path: str | Path) -> PipelineRunManifest:
    raw = Path(path).read_text(encoding="utf-8")
    payload = json.loads(raw)
    return PipelineRunManifest.model_validate(payload)


def load_latest_manifest(directory: str | Path) -> PipelineRunManifest | None:
    path = Path(directory)
    if not path.exists():
        return None

    manifest_paths = sorted(
        (item for item in path.glob("*.json") if item.is_file()),
        key=lambda item: item.stat().st_mtime,
    )
    if not manifest_paths:
        return None

    manifest = load_manifest(manifest_paths[-1])
    manifest.manifest_path = str(manifest_paths[-1])
    return manifest


def build_status_report(directory: str | Path) -> PipelineStatusReport:
    path = Path(directory)
    manifests = sorted(
        (item for item in path.glob("*.json") if item.is_file()),
        key=lambda item: item.stat().st_mtime,
    ) if path.exists() else []
    latest_manifest = load_latest_manifest(path) if manifests else None
    return PipelineStatusReport(
        manifest_directory=str(path),
        manifest_count=len(manifests),
        latest_manifest=latest_manifest,
    )
