from datetime import UTC, date, datetime

import pytest

from app.evals.calibration import (
    CalibrationObservation,
    brier_score,
    build_calibration_report,
    calibration_curve,
)
from app.evals.drift import (
    DriftObservation,
    compute_delta,
    summarize_deltas,
    summarize_drift_observations,
)
from app.evals.replay import (
    ReplayPoint,
    build_replay,
    build_replay_series,
    group_replay_by_family,
    group_replay_by_market,
    summarize_replay,
)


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


def test_calibration_report_groups_by_family() -> None:
    observations = [
        CalibrationObservation(
            market_id="m1",
            market_family="us_macro",
            p_engine=0.7,
            p_market=0.65,
            outcome=1,
        ),
        CalibrationObservation(
            market_id="m2",
            market_family="us_macro",
            p_engine=0.2,
            p_market=0.25,
            outcome=0,
        ),
        CalibrationObservation(
            market_id="m3",
            market_family="crypto",
            p_engine=0.55,
            p_market=0.5,
            outcome=1,
        ),
    ]

    report = build_calibration_report(observations, bins=2)

    assert report.sample_count == 3
    assert report.overall.sample_count == 3
    assert set(report.by_family) == {"crypto", "us_macro"}
    assert report.by_family["us_macro"].sample_count == 2
    assert report.by_family["crypto"].calibration_curve[1].count == 1


def test_drift_report_groups_by_family() -> None:
    observations = [
        DriftObservation(
            market_id="m1",
            market_family="us_macro",
            p_market=0.5,
            p_engine=0.6,
        ),
        DriftObservation(
            market_id="m2",
            market_family="us_macro",
            p_market=0.4,
            p_engine=0.3,
        ),
        DriftObservation(
            market_id="m3",
            market_family="crypto",
            p_market=0.2,
            p_engine=0.4,
        ),
    ]

    report = summarize_drift_observations(observations)

    assert report.sample_count == 3
    assert report.overall.count == 3
    assert report.by_family["us_macro"].count == 2
    assert report.by_family["crypto"].positive_share == pytest.approx(1.0)


def test_replay_helpers_group_and_summarize() -> None:
    points = [
        ReplayPoint(
            market_id="m2",
            market_family="crypto",
            question="Will BTC hit 100k?",
            log_date=date(2026, 3, 18),
            observed_at=datetime(2026, 3, 18, 14, tzinfo=UTC),
            p_market=0.42,
            p_engine=0.51,
            delta=0.09,
            confidence_band="medium",
            top_evidence=["ETF flows"],
            scenario_summary="BTC strength continues.",
        ),
        ReplayPoint(
            market_id="m1",
            market_family="us_macro",
            question="Will CPI print below expectations?",
            log_date=date(2026, 3, 17),
            observed_at=datetime(2026, 3, 17, 14, tzinfo=UTC),
            p_market=0.61,
            p_engine=0.58,
            delta=-0.03,
            confidence_band="medium",
            top_evidence=["rent prints"],
            scenario_summary="CPI remains sticky.",
        ),
        ReplayPoint(
            market_id="m1",
            market_family="us_macro",
            question="Will CPI print below expectations?",
            log_date=date(2026, 3, 18),
            observed_at=datetime(2026, 3, 18, 14, tzinfo=UTC),
            p_market=0.6,
            p_engine=0.57,
            delta=-0.03,
            confidence_band="medium",
            top_evidence=["wages"],
            scenario_summary="Late inflation data stays firm.",
            outcome=1,
        ),
    ]

    ordered = build_replay(points)
    assert ordered[0].market_family == "crypto"

    market_groups = group_replay_by_market(points)
    family_groups = group_replay_by_family(points)
    replay_series = build_replay_series(points)
    summary = summarize_replay(points)

    assert set(market_groups) == {"m1", "m2"}
    assert set(family_groups) == {"crypto", "us_macro"}
    assert len(replay_series) == 2
    assert replay_series[0].market_id == "m1"
    assert summary.sample_count == 3
    assert summary.market_count == 2
    assert summary.family_count == 2
    assert summary.resolved_count == 1
