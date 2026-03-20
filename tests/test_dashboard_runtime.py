from __future__ import annotations

from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.dashboard.runtime import build_counterfactual_override
from app.dashboard.ui import branch_probability_rows, evidence_overlap


def test_build_counterfactual_override_keeps_flow_shape() -> None:
    override = build_counterfactual_override(
        market_probability=0.72,
        base_flow_signal={
            "market_id": "m1",
            "observed_at": "2026-03-19T10:00:00Z",
            "spread_bps": 21.0,
            "bid_ask_imbalance": 0.25,
            "large_trade_ratio": 0.4,
            "volume_regime": "elevated",
            "spread_regime": "tight",
            "information_arrival": False,
            "flow_narrative": "Base flow",
            "diagnostic_json": {"window_volume_usd": 1200},
        },
        bid_ask_imbalance=0.61,
        large_trade_ratio=0.83,
        spread_bps=9.0,
        information_arrival=True,
        flow_narrative="Counterfactual flow",
        summary="New summary",
        top_unknowns_text="Fed path, payroll surprise",
    )

    assert override["market_probability"] == 0.72
    assert override["summary"] == "New summary"
    assert override["top_unknowns"] == ["Fed path", "payroll surprise"]
    assert override["flow_signal"]["bid_ask_imbalance"] == 0.61
    assert override["flow_signal"]["large_trade_ratio"] == 0.83
    assert override["flow_signal"]["spread_bps"] == 9.0
    assert override["flow_signal"]["information_arrival"] is True
    assert override["flow_signal"]["volume_regime"] == "elevated"


def test_dashboard_diff_helpers_compare_runs() -> None:
    run_a = {
        "scenario_json": {
            "scenarios": [
                {"name": "Base", "p": 0.5},
                {"name": "Bull", "p": 0.3},
            ]
        },
        "trace_json": {"evidence": {"ranked_evidence_ids": ["ev-1", "ev-2"]}},
    }
    run_b = {
        "scenario_json": {
            "scenarios": [
                {"name": "Base", "p": 0.4},
                {"name": "Bear", "p": 0.35},
            ]
        },
        "trace_json": {"evidence": {"ranked_evidence_ids": ["ev-2", "ev-3"]}},
    }

    rows = branch_probability_rows(run_a, run_b)
    assert rows[0]["scenario"] == "Base"
    assert rows[0]["shift"] == -0.1

    overlap = evidence_overlap(run_a, run_b)
    assert overlap["shared"] == ["ev-2"]
    assert overlap["only_left"] == ["ev-1"]
    assert overlap["only_right"] == ["ev-3"]


def test_dashboard_cta_buttons_navigate_without_session_state_errors() -> None:
    app_path = Path(__file__).resolve().parents[1] / "app" / "dashboard" / "app.py"

    for label, expected_page in (
        ("See Market Story", "Market Story"),
        ("Compare Runs", "Compare Runs"),
        ("Open What If", "What If"),
    ):
        app_test = AppTest.from_file(str(app_path))
        app_test.run(timeout=120)

        button = next(widget for widget in app_test.button if widget.label == label)
        app_test = button.click().run(timeout=120)

        assert not app_test.exception
        assert app_test.button_group[0].value == expected_page
