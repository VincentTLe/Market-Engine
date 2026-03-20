from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime
from statistics import mean

from pydantic import BaseModel, Field


class ReplayPoint(BaseModel):
    market_id: str
    market_family: str
    question: str | None = None
    log_date: date
    observed_at: datetime | None = None
    resolved_at: date | None = None
    p_market: float = Field(ge=0, le=1)
    p_engine: float = Field(ge=0, le=1)
    delta: float
    confidence_band: str | None = None
    flow_context: str | None = None
    top_evidence: list[str] = Field(default_factory=list)
    scenario_summary: str | None = None
    key_unknowns: list[str] = Field(default_factory=list)
    change_my_mind: list[str] = Field(default_factory=list)
    outcome: int | None = Field(default=None, ge=0, le=1)
    notes: list[str] = Field(default_factory=list)


class ReplaySeries(BaseModel):
    market_id: str
    market_family: str
    question: str | None = None
    points: list[ReplayPoint] = Field(default_factory=list)


class ReplaySummary(BaseModel):
    sample_count: int = Field(ge=0)
    market_count: int = Field(ge=0)
    family_count: int = Field(ge=0)
    first_log_date: date | None = None
    last_log_date: date | None = None
    mean_market_probability: float = Field(ge=0, le=1)
    mean_engine_probability: float = Field(ge=0, le=1)
    mean_delta: float
    mean_absolute_delta: float = Field(ge=0)
    max_absolute_delta: float = Field(ge=0)
    resolved_count: int = Field(ge=0)


def build_replay(points: list[ReplayPoint]) -> list[ReplayPoint]:
    return sorted(
        points,
        key=lambda point: (
            point.market_family,
            point.market_id,
            point.log_date,
            point.observed_at.isoformat() if point.observed_at else "",
        ),
    )


def group_replay_by_market(points: list[ReplayPoint]) -> dict[str, list[ReplayPoint]]:
    grouped: dict[str, list[ReplayPoint]] = defaultdict(list)
    for point in build_replay(points):
        grouped[point.market_id].append(point)
    return dict(grouped)


def group_replay_by_family(points: list[ReplayPoint]) -> dict[str, list[ReplayPoint]]:
    grouped: dict[str, list[ReplayPoint]] = defaultdict(list)
    for point in build_replay(points):
        grouped[point.market_family].append(point)
    return dict(grouped)


def build_replay_series(points: list[ReplayPoint]) -> list[ReplaySeries]:
    market_groups = group_replay_by_market(points)
    first_by_market = {point.market_id: point for point in build_replay(points)}
    return [
        ReplaySeries(
            market_id=market_id,
            market_family=market_points[0].market_family,
            question=first_by_market[market_id].question,
            points=market_points,
        )
        for market_id, market_points in sorted(market_groups.items())
    ]


def summarize_replay(points: list[ReplayPoint]) -> ReplaySummary:
    if not points:
        return ReplaySummary(
            sample_count=0,
            market_count=0,
            family_count=0,
            first_log_date=None,
            last_log_date=None,
            mean_market_probability=0.0,
            mean_engine_probability=0.0,
            mean_delta=0.0,
            mean_absolute_delta=0.0,
            max_absolute_delta=0.0,
            resolved_count=0,
        )

    sorted_points = build_replay(points)
    deltas = [point.delta for point in sorted_points]
    resolved_count = sum(1 for point in sorted_points if point.outcome is not None)
    return ReplaySummary(
        sample_count=len(sorted_points),
        market_count=len({point.market_id for point in sorted_points}),
        family_count=len({point.market_family for point in sorted_points}),
        first_log_date=sorted_points[0].log_date,
        last_log_date=sorted_points[-1].log_date,
        mean_market_probability=round(mean(point.p_market for point in sorted_points), 4),
        mean_engine_probability=round(mean(point.p_engine for point in sorted_points), 4),
        mean_delta=round(mean(deltas), 4),
        mean_absolute_delta=round(mean(abs(delta) for delta in deltas), 4),
        max_absolute_delta=round(max(abs(delta) for delta in deltas), 4),
        resolved_count=resolved_count,
    )
