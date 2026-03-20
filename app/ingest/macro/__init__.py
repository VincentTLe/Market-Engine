"""Macro source ingestion package."""

from app.ingest.macro.fred import DEFAULT_FRED_SERIES, FredClient, FredSeriesDefinition

__all__ = ["DEFAULT_FRED_SERIES", "FredClient", "FredSeriesDefinition"]
