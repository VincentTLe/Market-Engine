from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class ScenarioNode(BaseModel):
    name: str
    p: float = Field(ge=0, le=1)
    description: str
    triggers: list[str] = Field(default_factory=list)
    invalidators: list[str] = Field(default_factory=list)


class ScenarioOutput(BaseModel):
    market_id: str
    run_type: Literal["normal", "counterfactual"]
    engine_probability: float = Field(ge=0, le=1)
    market_probability: float | None = Field(default=None, ge=0, le=1)
    delta: float | None = None
    confidence_band: Literal["low", "medium", "high"]
    flow_context: str | None = None
    scenarios: list[ScenarioNode]
    key_unknowns: list[str] = Field(default_factory=list)
    change_my_mind: list[str] = Field(default_factory=list)
    evidence_ids_used: list[str] = Field(default_factory=list)
    models_used: dict[str, str] = Field(default_factory=dict)
    trace_json: dict[str, Any] = Field(default_factory=dict)
