from __future__ import annotations

from datetime import date

from pydantic import BaseModel, Field


class ReplayPoint(BaseModel):
    market_id: str
    log_date: date
    p_market: float = Field(ge=0, le=1)
    p_engine: float = Field(ge=0, le=1)
    delta: float


def build_replay(points: list[ReplayPoint]) -> list[ReplayPoint]:
    return sorted(points, key=lambda point: (point.market_id, point.log_date))
