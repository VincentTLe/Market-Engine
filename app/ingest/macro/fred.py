from __future__ import annotations

from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Self

import httpx
from pydantic import BaseModel, Field

from app.core.config import Settings, get_settings
from app.ingest.types import EvidenceCandidate

DEFAULT_TIMEOUT_SECONDS = 20.0
DEFAULT_USER_AGENT = "market-scenario-engine/0.1"


class FredSeriesDefinition(BaseModel):
    series_id: str
    title: str
    market_families: list[str] = Field(default_factory=lambda: ["us_macro"])
    keywords: list[str] = Field(default_factory=list)
    authority_score: float = Field(default=0.98, ge=0, le=1)
    units_hint: str | None = None


class FredObservationPayload(BaseModel):
    date: str
    value: str


class FredObservationsPayload(BaseModel):
    observations: list[FredObservationPayload]


DEFAULT_FRED_SERIES: tuple[FredSeriesDefinition, ...] = (
    FredSeriesDefinition(
        series_id="CPIAUCSL",
        title="Consumer Price Index for All Urban Consumers",
        keywords=["cpi", "inflation", "prices"],
        units_hint="index",
    ),
    FredSeriesDefinition(
        series_id="UNRATE",
        title="Civilian Unemployment Rate",
        keywords=["unemployment", "jobs", "labor", "employment"],
        units_hint="percent",
    ),
    FredSeriesDefinition(
        series_id="FEDFUNDS",
        title="Effective Federal Funds Rate",
        keywords=["fed", "rates", "rate cuts", "fomc"],
        units_hint="percent",
    ),
    FredSeriesDefinition(
        series_id="PAYEMS",
        title="All Employees, Total Nonfarm Payrolls",
        keywords=["payrolls", "jobs", "employment"],
        units_hint="thousands",
    ),
)


def _parse_observation_date(value: str) -> datetime:
    return datetime.fromisoformat(f"{value}T00:00:00+00:00").astimezone(UTC)


def _build_fred_series_url(series_id: str) -> str:
    return f"https://fred.stlouisfed.org/series/{series_id}"


def _build_summary(series: FredSeriesDefinition, observation: FredObservationPayload) -> str:
    units = f" ({series.units_hint})" if series.units_hint else ""
    return (
        f"{series.title} latest FRED reading is {observation.value}{units} "
        f"for {observation.date}."
    )


class FredClient:
    def __init__(
        self,
        *,
        settings: Settings | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(
            base_url=self.settings.fred_base_url,
            headers={"Accept": "application/json", "User-Agent": DEFAULT_USER_AGENT},
            timeout=DEFAULT_TIMEOUT_SECONDS,
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_args: object) -> None:
        await self.aclose()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    def available(self) -> bool:
        return bool(self.settings.fred_api_key)

    async def latest_observation(self, series_id: str) -> FredObservationPayload:
        if not self.available():
            raise RuntimeError("FRED API key is not configured.")

        response = await self._client.get(
            "/fred/series/observations",
            params={
                "series_id": series_id,
                "api_key": self.settings.fred_api_key,
                "file_type": "json",
                "sort_order": "desc",
                "limit": 12,
            },
        )
        response.raise_for_status()
        payload = FredObservationsPayload.model_validate(response.json())
        for observation in payload.observations:
            if observation.value != ".":
                return observation
        raise ValueError(f"FRED series {series_id} returned no usable observations.")

    async def fetch_candidates(
        self,
        *,
        series_definitions: Sequence[FredSeriesDefinition] = DEFAULT_FRED_SERIES,
    ) -> list[EvidenceCandidate]:
        candidates: list[EvidenceCandidate] = []
        for series in series_definitions:
            observation = await self.latest_observation(series.series_id)
            summary = _build_summary(series, observation)
            candidates.append(
                EvidenceCandidate(
                    candidate_id=f"fred:{series.series_id}:{observation.date}",
                    source="fred",
                    title=f"{series.title} ({series.series_id})",
                    url=_build_fred_series_url(series.series_id),
                    summary=summary,
                    content=summary,
                    published_at=_parse_observation_date(observation.date),
                    authority_score=series.authority_score,
                    market_families=list(series.market_families),
                    keywords=list(series.keywords),
                    source_metadata={
                        "series_id": series.series_id,
                        "observation_date": observation.date,
                        "observation_value": observation.value,
                    },
                )
            )
        return candidates
