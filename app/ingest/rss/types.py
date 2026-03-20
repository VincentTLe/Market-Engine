from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RssSourceDefinition(BaseModel):
    key: str
    feed_url: str
    authority_score: float = Field(ge=0, le=1)
    market_families: list[str] = Field(default_factory=list)
    default_keywords: list[str] = Field(default_factory=list)
    publisher: str | None = None


class RssFeedEntry(BaseModel):
    entry_id: str
    title: str
    url: str
    summary: str | None = None
    content: str | None = None
    published_at: datetime | None = None
    raw_payload: dict[str, Any] = Field(default_factory=dict)
