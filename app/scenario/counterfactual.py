from __future__ import annotations

from typing import Any

from app.scenario.engine import ScenarioEngine
from app.scenario.output_schema import ScenarioOutput
from app.world_state.types import WorldState


async def run_counterfactual(
    world_state: WorldState,
    override: dict[str, Any],
    *,
    engine: ScenarioEngine | None = None,
) -> ScenarioOutput:
    mutated = world_state.apply_override(override)
    scenario_engine = engine or ScenarioEngine()
    return await scenario_engine.run(
        mutated,
        run_type="counterfactual",
        counterfactual_override=override,
    )


def diff_scenario_outputs(base: ScenarioOutput, mutated: ScenarioOutput) -> dict[str, float | None]:
    return {
        "engine_probability_delta": (
            None
            if base.engine_probability is None or mutated.engine_probability is None
            else round(mutated.engine_probability - base.engine_probability, 3)
        ),
        "market_probability_delta": (
            None
            if base.market_probability is None or mutated.market_probability is None
            else round(mutated.market_probability - base.market_probability, 3)
        ),
    }
