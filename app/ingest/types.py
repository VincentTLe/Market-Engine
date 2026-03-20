from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field, field_validator

from app.world_state.types import EvidenceItem


class EvidenceCandidate(BaseModel):
    candidate_id: str
    source: str
    title: str
    url: str
    summary: str | None = None
    content: str | None = None
    published_at: datetime | None = None
    authority_score: float = Field(default=0.5, ge=0, le=1)
    market_families: list[str] = Field(default_factory=list)
    keywords: list[str] = Field(default_factory=list)
    source_metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("market_families", "keywords")
    @classmethod
    def _normalize_strings(cls, value: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for item in value:
            cleaned = item.strip().lower()
            if not cleaned or cleaned in seen:
                continue
            normalized.append(cleaned)
            seen.add(cleaned)
        return normalized

    def as_evidence_item(self) -> EvidenceItem:
        return EvidenceItem(
            evidence_id=self.candidate_id,
            source=self.source,
            title=self.title,
            summary=self.summary,
            content=self.content,
            published_at=self.published_at,
            authority_score=self.authority_score,
            url=self.url,
        )
