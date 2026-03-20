from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.flow.types import FlowSignal


def utc_now() -> datetime:
    return datetime.now(UTC)


class EvidenceItem(BaseModel):
    evidence_id: str
    source: str
    title: str
    summary: str | None = None
    content: str | None = None
    published_at: datetime | None = None
    authority_score: float = Field(default=0.5, ge=0, le=1)
    url: str | None = None


class Entity(BaseModel):
    name: str
    entity_type: str
    aliases: list[str] = Field(default_factory=list)


class Claim(BaseModel):
    claim_id: str
    text: str
    polarity: Literal["support", "oppose", "neutral"]
    confidence: float = Field(ge=0, le=1)
    evidence_ids: list[str] = Field(default_factory=list)


class Catalyst(BaseModel):
    name: str
    description: str | None = None
    happens_at: datetime | None = None
    horizon_days: int | None = None


class WorldState(BaseModel):
    market_id: str
    question: str
    market_family: str
    market_probability: float = Field(ge=0, le=1)
    flow_signal: FlowSignal | None = None
    entities: list[Entity] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list)
    catalysts: list[Catalyst] = Field(default_factory=list)
    evidence: list[EvidenceItem] = Field(default_factory=list)
    top_unknowns: list[str] = Field(default_factory=list)
    summary: str = ""
    built_at: datetime = Field(default_factory=utc_now)

    def apply_override(self, override: dict[str, Any]) -> WorldState:
        payload = self.model_dump(mode="python")
        payload.update(override)
        return WorldState.model_validate(payload)
