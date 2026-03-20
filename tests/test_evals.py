import pytest

from app.evals.calibration import brier_score, calibration_curve
from app.evals.drift import compute_delta, summarize_deltas


def test_brier_score_and_calibration_curve() -> None:
    predictions = [0.8, 0.2, 0.7, 0.1]
    outcomes = [1, 0, 1, 0]

    assert brier_score(predictions, outcomes) == pytest.approx(0.045)

    curve = calibration_curve(predictions, outcomes, bins=2)
    assert len(curve) == 2
    assert sum(bucket.count for bucket in curve) == 4


def test_delta_summary_uses_absolute_error() -> None:
    deltas = [compute_delta(0.6, 0.5), compute_delta(0.3, 0.45), compute_delta(0.8, 0.6)]
    summary = summarize_deltas(deltas)

    assert summary.count == 3
    assert summary.max_absolute_delta == pytest.approx(0.2)
