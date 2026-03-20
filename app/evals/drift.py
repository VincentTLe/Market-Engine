from __future__ import annotations

from statistics import mean, median

from pydantic import BaseModel, Field


class DeltaSummary(BaseModel):
    mean_delta: float
    median_delta: float
    mean_absolute_delta: float
    max_absolute_delta: float = Field(ge=0)
    count: int = Field(ge=0)


def compute_delta(p_engine: float, p_market: float) -> float:
    return round(p_engine - p_market, 3)


def summarize_deltas(deltas: list[float]) -> DeltaSummary:
    if not deltas:
        return DeltaSummary(
            mean_delta=0.0,
            median_delta=0.0,
            mean_absolute_delta=0.0,
            max_absolute_delta=0.0,
            count=0,
        )
    absolute = [abs(delta) for delta in deltas]
    return DeltaSummary(
        mean_delta=round(mean(deltas), 4),
        median_delta=round(median(deltas), 4),
        mean_absolute_delta=round(mean(absolute), 4),
        max_absolute_delta=round(max(absolute), 4),
        count=len(deltas),
    )
