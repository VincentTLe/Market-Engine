from __future__ import annotations

from datetime import UTC, datetime

import pytest

from app.scenario.engine import ScenarioEngine
from app.world_state.types import Catalyst, Claim, EvidenceItem, WorldState
from tests.scenario_fakes import FakeScenarioRouter


def _build_world_state() -> WorldState:
    now = datetime.now(UTC)
    return WorldState(
        market_id="m1",
        question="Will CPI come in below expectations this month?",
        market_family="us_macro",
        market_probability=0.58,
        entities=[],
        claims=[
            Claim(
                claim_id="ev-1",
                text="Shelter inflation is cooling.",
                polarity="support",
                confidence=0.8,
                evidence_ids=["ev-1"],
            ),
            Claim(
                claim_id="ev-2",
                text="Services inflation remains sticky.",
                polarity="oppose",
                confidence=0.7,
                evidence_ids=["ev-2"],
            ),
        ],
        catalysts=[Catalyst(name="CPI release", horizon_days=7)],
        evidence=[
            EvidenceItem(
                evidence_id="ev-1",
                source="macro_rss",
                title="Shelter inflation cools further",
                summary="Rent measures continue easing.",
                published_at=now,
                authority_score=0.85,
                url="https://example.com/1",
            ),
            EvidenceItem(
                evidence_id="ev-2",
                source="macro_rss",
                title="Services inflation remains sticky",
                summary="Core services show upside risk.",
                published_at=now,
                authority_score=0.8,
                url="https://example.com/2",
            ),
        ],
        top_unknowns=["How much shelter flows through this month?"],
        summary="Flow and evidence both matter for the CPI print.",
    )


@pytest.mark.asyncio
async def test_scenario_engine_uses_llm_role_outputs() -> None:
    engine = ScenarioEngine(router=FakeScenarioRouter())

    scenario = await engine.run(_build_world_state())

    assert scenario.engine_probability == pytest.approx(0.61)
    assert scenario.confidence_band == "medium"
    assert scenario.flow_context == "Flow looks informed and leans YES."
    assert scenario.evidence_ids_used == ["ev-1", "ev-2"]
    assert scenario.models_used["spec"] == "fake:extract-model"
    assert scenario.models_used["synthesizer"] == "fake:synth-model"
    assert scenario.trace_json["spec"]["normalized_proposition"] == (
        "US CPI will print below consensus."
    )
