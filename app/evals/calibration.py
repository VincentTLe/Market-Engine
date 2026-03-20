from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from datetime import date, datetime

from pydantic import BaseModel, Field


class CalibrationBin(BaseModel):
    lower: float = Field(ge=0, le=1)
    upper: float = Field(ge=0, le=1)
    predicted_mean: float = Field(ge=0, le=1)
    observed_rate: float = Field(ge=0, le=1)
    count: int = Field(ge=0)


class CalibrationObservation(BaseModel):
    market_id: str
    market_family: str
    p_engine: float = Field(ge=0, le=1)
    outcome: int = Field(ge=0, le=1)
    p_market: float | None = Field(default=None, ge=0, le=1)
    observed_at: datetime | None = None
    resolved_at: date | None = None


class CalibrationFamilyReport(BaseModel):
    market_family: str
    sample_count: int = Field(ge=0)
    brier_score: float = Field(ge=0)
    mean_predicted_probability: float = Field(ge=0, le=1)
    mean_observed_rate: float = Field(ge=0, le=1)
    mean_market_probability: float | None = Field(default=None, ge=0, le=1)
    mean_engine_minus_market: float | None = None
    mean_absolute_engine_minus_market: float | None = Field(default=None, ge=0)
    mean_engine_minus_outcome: float = Field()
    mean_absolute_engine_minus_outcome: float = Field(ge=0)
    calibration_curve: list[CalibrationBin] = Field(default_factory=list)


class CalibrationReport(BaseModel):
    sample_count: int = Field(ge=0)
    overall: CalibrationFamilyReport
    by_family: dict[str, CalibrationFamilyReport] = Field(default_factory=dict)


def brier_score(predictions: list[float], outcomes: list[int]) -> float:
    if len(predictions) != len(outcomes):
        raise ValueError("predictions and outcomes must have the same length")
    if not predictions:
        raise ValueError("at least one prediction is required")
    squared_errors = [
        (prediction - outcome) ** 2
        for prediction, outcome in zip(predictions, outcomes, strict=True)
    ]
    return round(sum(squared_errors) / len(squared_errors), 6)


def calibration_curve(
    predictions: list[float],
    outcomes: list[int],
    *,
    bins: int = 10,
) -> list[CalibrationBin]:
    if len(predictions) != len(outcomes):
        raise ValueError("predictions and outcomes must have the same length")
    if bins <= 0:
        raise ValueError("bins must be positive")

    edges = [index / bins for index in range(bins + 1)]
    buckets: list[list[tuple[float, int]]] = [[] for _ in range(bins)]
    for prediction, outcome in zip(predictions, outcomes, strict=True):
        bucket_index = min(int(prediction * bins), bins - 1)
        buckets[bucket_index].append((prediction, outcome))

    result: list[CalibrationBin] = []
    for index, bucket in enumerate(buckets):
        if bucket:
            predicted_mean = sum(item[0] for item in bucket) / len(bucket)
            observed_rate = sum(item[1] for item in bucket) / len(bucket)
        else:
            predicted_mean = 0.0
            observed_rate = 0.0
        result.append(
            CalibrationBin(
                lower=edges[index],
                upper=edges[index + 1],
                predicted_mean=round(predicted_mean, 4),
                observed_rate=round(observed_rate, 4),
                count=len(bucket),
            )
        )
    return result


def _safe_mean(values: Sequence[float]) -> float:
    if not values:
        return 0.0
    return sum(values) / len(values)


def _build_family_report(
    market_family: str,
    observations: Sequence[CalibrationObservation],
    *,
    bins: int,
) -> CalibrationFamilyReport:
    predictions = [observation.p_engine for observation in observations]
    outcomes = [observation.outcome for observation in observations]
    market_probabilities = [
        observation.p_market
        for observation in observations
        if observation.p_market is not None
    ]
    market_deltas = [
        observation.p_engine - observation.p_market
        for observation in observations
        if observation.p_market is not None
    ]
    outcome_deltas = [observation.p_engine - observation.outcome for observation in observations]

    return CalibrationFamilyReport(
        market_family=market_family,
        sample_count=len(observations),
        brier_score=brier_score(predictions, outcomes) if observations else 0.0,
        mean_predicted_probability=round(_safe_mean(predictions), 4),
        mean_observed_rate=round(_safe_mean(outcomes), 4),
        mean_market_probability=(
            round(_safe_mean(market_probabilities), 4) if market_probabilities else None
        ),
        mean_engine_minus_market=round(_safe_mean(market_deltas), 4) if market_deltas else None,
        mean_absolute_engine_minus_market=(
            round(_safe_mean([abs(delta) for delta in market_deltas]), 4)
            if market_deltas
            else None
        ),
        mean_engine_minus_outcome=round(_safe_mean(outcome_deltas), 4),
        mean_absolute_engine_minus_outcome=round(
            _safe_mean([abs(delta) for delta in outcome_deltas]),
            4,
        ),
        calibration_curve=calibration_curve(predictions, outcomes, bins=bins)
        if observations
        else [],
    )


def build_calibration_report(
    observations: Sequence[CalibrationObservation],
    *,
    bins: int = 10,
) -> CalibrationReport:
    grouped: dict[str, list[CalibrationObservation]] = defaultdict(list)
    for observation in observations:
        grouped[observation.market_family].append(observation)

    overall = _build_family_report("overall", observations, bins=bins)
    by_family = {
        market_family: _build_family_report(market_family, family_observations, bins=bins)
        for market_family, family_observations in sorted(grouped.items())
    }

    return CalibrationReport(
        sample_count=len(observations),
        overall=overall,
        by_family=by_family,
    )
