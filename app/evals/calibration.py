from __future__ import annotations

from pydantic import BaseModel, Field


class CalibrationBin(BaseModel):
    lower: float = Field(ge=0, le=1)
    upper: float = Field(ge=0, le=1)
    predicted_mean: float = Field(ge=0, le=1)
    observed_rate: float = Field(ge=0, le=1)
    count: int = Field(ge=0)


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
