from __future__ import annotations

from collections.abc import Mapping
from functools import lru_cache

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class FamilyConfig(BaseModel):
    sources: list[str]
    catalyst_horizon_days: int = Field(gt=0)
    evidence_decay_hours: int = Field(gt=0)
    flow_large_trade_threshold_usd: float = Field(gt=0)


DEFAULT_FAMILY_CONFIG: Mapping[str, FamilyConfig] = {
    "us_macro": FamilyConfig(
        sources=["fred", "bls", "fomc_calendar", "macro_rss"],
        catalyst_horizon_days=30,
        evidence_decay_hours=72,
        flow_large_trade_threshold_usd=500,
    ),
    "crypto": FamilyConfig(
        sources=["coingecko", "crypto_rss"],
        catalyst_horizon_days=7,
        evidence_decay_hours=12,
        flow_large_trade_threshold_usd=1000,
    ),
    "ai_megacap": FamilyConfig(
        sources=["tech_rss", "sec_filings", "company_blogs"],
        catalyst_horizon_days=14,
        evidence_decay_hours=48,
        flow_large_trade_threshold_usd=500,
    ),
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    gemini_api_key: str | None = None
    groq_api_key: str | None = None
    anthropic_api_key: str | None = None
    openai_api_key: str | None = None
    ollama_base_url: str | None = None
    fred_api_key: str | None = None

    gemini_model: str = "gemini-2.5-flash"
    extract_model: str = "llama-3.1-8b-instant"
    reason_model: str = "llama-3.1-8b-instant"
    reason_fallback_model: str = "claude-haiku-4-5"
    synthesize_model: str = "claude-sonnet-4-6"
    synthesize_fallback_model: str = "gpt-4.1"
    ollama_chat_model: str = "deepseek-r1:8b"

    polymarket_gamma_url: str = "https://gamma-api.polymarket.com"
    polymarket_clob_url: str = "https://clob.polymarket.com"
    polymarket_data_url: str = "https://data-api.polymarket.com"
    coingecko_base_url: str = "https://api.coingecko.com/api/v3"
    fred_base_url: str = "https://api.stlouisfed.org"

    database_url: str = "sqlite+aiosqlite:///./data/mse.db"
    chroma_persist_directory: str = "./data/chroma"
    pipeline_manifest_directory: str = "./data/manifests"

    log_level: str = "INFO"
    fetch_interval_minutes: int = 30
    max_tracked_markets: int = 20
    demo_max_markets: int = 4
    demo_trade_limit: int = 20
    demo_snapshot_history_limit: int = 4
    demo_evidence_limit: int = 4
    demo_feed_items_per_source: int = 5
    llm_retry_max_attempts: int = 2
    llm_rate_limit_cooldown_seconds: int = 60

    @property
    def family_config(self) -> Mapping[str, FamilyConfig]:
        return DEFAULT_FAMILY_CONFIG


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
