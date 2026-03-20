from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.scenario.output_schema import ScenarioNode


class SpecAgentOutput(BaseModel):
    normalized_proposition: str
    ambiguities: list[str] = Field(default_factory=list)
    resolution_notes: list[str] = Field(default_factory=list)


class EvidenceAgentOutput(BaseModel):
    ranked_evidence_ids: list[str] = Field(default_factory=list)
    top_supporting_points: list[str] = Field(default_factory=list)
    top_contradicting_points: list[str] = Field(default_factory=list)
    flow_interpretation: str = ""


class BaseRateAgentOutput(BaseModel):
    prior_probability: float = Field(ge=0, le=1)
    analogs: list[str] = Field(default_factory=list)
    why_this_case_is_different: list[str] = Field(default_factory=list)


class CaseAgentOutput(BaseModel):
    thesis: str
    supporting_evidence_ids: list[str] = Field(default_factory=list)
    triggers: list[str] = Field(default_factory=list)
    invalidators: list[str] = Field(default_factory=list)


class CriticAgentOutput(BaseModel):
    assumption_failures: list[str] = Field(default_factory=list)
    missing_evidence: list[str] = Field(default_factory=list)
    change_my_mind: list[str] = Field(default_factory=list)


class SynthesizerAgentOutput(BaseModel):
    engine_probability: float = Field(ge=0, le=1)
    confidence_band: Literal["low", "medium", "high"]
    scenarios: list[ScenarioNode] = Field(default_factory=list)
    key_unknowns: list[str] = Field(default_factory=list)
    reasoning_summary: str
