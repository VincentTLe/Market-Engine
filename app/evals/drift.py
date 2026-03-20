from __future__ import annotations

from collections import defaultdict
from statistics import mean, median

from pydantic import BaseModel, Field


class DeltaSummary(BaseModel):
    mean_delta: float
    median_delta: float
    mean_absolute_delta: float
    max_absolute_delta: float = Field(ge=0)
    count: int = Field(ge=0)
    positive_share: float = Field(ge=0, le=1)
    negative_share: float = Field(ge=0, le=1)
    near_zero_share: float = Field(ge=0, le=1)


class DriftObservation(BaseModel):
    market_id: str
    market_family: str
    p_market: float = Field(ge=0, le=1)
    p_engine: float = Field(ge=0, le=1)
    delta: float | None = None


class DriftFamilySummary(DeltaSummary):
    market_family: str


class DriftReport(BaseModel):
    sample_count: int = Field(ge=0)
    overall: DeltaSummary
    by_family: dict[str, DriftFamilySummary] = Field(default_factory=dict)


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
            positive_share=0.0,
            negative_share=0.0,
            near_zero_share=0.0,
        )
    absolute = [abs(delta) for delta in deltas]
    positive = sum(1 for delta in deltas if delta > 0)
    negative = sum(1 for delta in deltas if delta < 0)
    near_zero = sum(1 for delta in deltas if abs(delta) < 0.05)
    return DeltaSummary(
        mean_delta=round(mean(deltas), 4),
        median_delta=round(median(deltas), 4),
        mean_absolute_delta=round(mean(absolute), 4),
        max_absolute_delta=round(max(absolute), 4),
        count=len(deltas),
        positive_share=round(positive / len(deltas), 4),
        negative_share=round(negative / len(deltas), 4),
        near_zero_share=round(near_zero / len(deltas), 4),
    )


def summarize_drift_observations(observations: list[DriftObservation]) -> DriftReport:
    deltas = [observation.delta if observation.delta is not None else compute_delta(
        observation.p_engine,
        observation.p_market,
    ) for observation in observations]
    grouped: dict[str, list[float]] = defaultdict(list)
    for observation, delta in zip(observations, deltas, strict=True):
        grouped[observation.market_family].append(delta)

    return DriftReport(
        sample_count=len(observations),
        overall=summarize_deltas(deltas),
        by_family={
            market_family: DriftFamilySummary(
                market_family=market_family,
                **summarize_deltas(family_deltas).model_dump(),
            )
            for market_family, family_deltas in sorted(grouped.items())
        },
    )
