from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.api.app import create_app
from app.scenario.engine import ScenarioEngine
from tests.scenario_fakes import FakeScenarioRouter


def _isoformat(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _build_payload() -> dict[str, object]:
    now = datetime.now(UTC).replace(microsecond=0)
    return {
        "market_id": "m1",
        "question": "Will CPI come in below expectations this month?",
        "market_family": "us_macro",
        "snapshot": {
            "market_id": "m1",
            "observed_at": _isoformat(now),
            "best_bid": 0.60,
            "best_ask": 0.61,
            "bids": [
                {"price": 0.60, "size": 120},
                {"price": 0.59, "size": 90},
            ],
            "asks": [
                {"price": 0.61, "size": 60},
                {"price": 0.62, "size": 25},
            ],
            "window_volume_usd": 3600,
        },
        "history": [
            {
                "market_id": "m1",
                "observed_at": _isoformat(now - timedelta(hours=3)),
                "best_bid": 0.53,
                "best_ask": 0.58,
                "bids": [{"price": 0.53, "size": 40}],
                "asks": [{"price": 0.58, "size": 45}],
                "window_volume_usd": 800,
            },
            {
                "market_id": "m1",
                "observed_at": _isoformat(now - timedelta(hours=2)),
                "best_bid": 0.54,
                "best_ask": 0.59,
                "bids": [{"price": 0.54, "size": 50}],
                "asks": [{"price": 0.59, "size": 55}],
                "window_volume_usd": 950,
            },
        ],
        "trades": [
            {
                "price": 0.61,
                "size": 1200,
                "side": "buy",
                "traded_at": _isoformat(now - timedelta(minutes=20)),
            },
            {
                "price": 0.60,
                "size": 900,
                "side": "buy",
                "traded_at": _isoformat(now - timedelta(minutes=15)),
            },
            {
                "price": 0.60,
                "size": 100,
                "side": "sell",
                "traded_at": _isoformat(now - timedelta(minutes=10)),
            },
        ],
        "evidence_items": [
            {
                "evidence_id": "ev-1",
                "source": "macro_rss",
                "title": "CPI release due Friday",
                "summary": "Economists expect softer inflation in the next print.",
                "published_at": _isoformat(now - timedelta(hours=6)),
                "authority_score": 0.8,
                "url": "https://example.com/cpi",
            },
            {
                "evidence_id": "ev-2",
                "source": "macro_rss",
                "title": "Shelter inflation remains sticky",
                "summary": "Several analysts still see upside risk in core services.",
                "published_at": _isoformat(now - timedelta(hours=4)),
                "authority_score": 0.7,
                "url": "https://example.com/shelter",
            },
        ],
    }


def test_pipeline_run_orchestrates_flow_world_state_and_scenario() -> None:
    client = TestClient(create_app(scenario_engine=ScenarioEngine(router=FakeScenarioRouter())))

    response = client.post("/pipeline/run", json=_build_payload())

    assert response.status_code == 200
    body = response.json()
    assert body["market_probability"] == 0.605
    assert body["flow_signal"]["information_arrival"] is True
    assert body["flow_signal"]["volume_regime"] == "spike"
    assert body["flow_classification"]["label"] == "informed"
    assert body["world_state"]["market_probability"] == 0.605
    assert body["world_state"]["catalysts"][0]["name"] == "CPI release due Friday"
    assert body["scenario"]["run_type"] == "normal"
    assert body["scenario"]["market_probability"] == 0.605


def test_pipeline_run_supports_counterfactual_override() -> None:
    client = TestClient(create_app(scenario_engine=ScenarioEngine(router=FakeScenarioRouter())))
    payload = _build_payload()
    payload["counterfactual_override"] = {
        "market_probability": 0.72,
        "top_unknowns": ["Fed speakers turn hawkish before the release."],
    }

    response = client.post("/pipeline/run", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["world_state"]["market_probability"] == 0.72
    assert body["world_state"]["top_unknowns"] == [
        "Fed speakers turn hawkish before the release."
    ]
    assert body["scenario"]["run_type"] == "counterfactual"
    assert body["scenario"]["market_probability"] == 0.72
    assert body["scenario"]["trace_json"]["counterfactual_override"]["market_probability"] == 0.72


def test_pipeline_run_rejects_unknown_market_family() -> None:
    client = TestClient(create_app(scenario_engine=ScenarioEngine(router=FakeScenarioRouter())))
    payload = _build_payload()
    payload["market_family"] = "sports"

    response = client.post("/pipeline/run", json=payload)

    assert response.status_code == 422
    assert "Unknown market_family" in response.json()["detail"]
