from __future__ import annotations

from datetime import UTC, date, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import (
    Enum as SqlEnum,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class MarketFamily(StrEnum):
    US_MACRO = "us_macro"
    CRYPTO = "crypto"
    AI_MEGACAP = "ai_megacap"
    OTHER = "other"


class RunType(StrEnum):
    NORMAL = "normal"
    COUNTERFACTUAL = "counterfactual"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=utc_now,
        onupdate=utc_now,
    )


class Market(TimestampMixin, Base):
    __tablename__ = "markets"

    id: Mapped[str] = mapped_column(String(128), primary_key=True)
    slug: Mapped[str | None] = mapped_column(String(255), unique=True, nullable=True)
    question: Mapped[str] = mapped_column(Text())
    resolution_criteria: Mapped[str | None] = mapped_column(Text(), nullable=True)
    family: Mapped[MarketFamily] = mapped_column(
        SqlEnum(MarketFamily),
        default=MarketFamily.OTHER,
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    source_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    snapshots: Mapped[list[MarketSnapshot]] = relationship(back_populates="market")
    flow_signals: Mapped[list[FlowSignalRecord]] = relationship(back_populates="market")
    evidence_items: Mapped[list[EvidenceRecord]] = relationship(back_populates="market")
    scenario_runs: Mapped[list[ScenarioRunRecord]] = relationship(back_populates="market")
    daily_logs: Mapped[list[DailyLogRecord]] = relationship(back_populates="market")


class MarketSnapshot(TimestampMixin, Base):
    __tablename__ = "market_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    yes_price: Mapped[float] = mapped_column(Float)
    no_price: Mapped[float] = mapped_column(Float)
    best_bid: Mapped[float | None] = mapped_column(Float, nullable=True)
    best_ask: Mapped[float | None] = mapped_column(Float, nullable=True)
    spread_bps: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume_24h: Mapped[float | None] = mapped_column(Float, nullable=True)
    orderbook_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    market: Mapped[Market] = relationship(back_populates="snapshots")


class FlowSignalRecord(TimestampMixin, Base):
    __tablename__ = "flow_signals"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True)
    snapshot_id: Mapped[int | None] = mapped_column(
        ForeignKey("market_snapshots.id"),
        nullable=True,
        index=True,
    )
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    spread_bps: Mapped[float] = mapped_column(Float)
    bid_ask_imbalance: Mapped[float] = mapped_column(Float)
    large_trade_ratio: Mapped[float] = mapped_column(Float)
    volume_regime: Mapped[str] = mapped_column(String(32))
    spread_regime: Mapped[str] = mapped_column(String(32))
    information_arrival: Mapped[bool] = mapped_column(Boolean, default=False)
    flow_narrative: Mapped[str] = mapped_column(Text())
    diagnostic_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    market: Mapped[Market] = relationship(back_populates="flow_signals")


class EvidenceRecord(TimestampMixin, Base):
    __tablename__ = "evidence_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str | None] = mapped_column(
        ForeignKey("markets.id"),
        nullable=True,
        index=True,
    )
    source: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(String(512))
    url: Mapped[str] = mapped_column(String(1024), unique=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    summary: Mapped[str | None] = mapped_column(Text(), nullable=True)
    content: Mapped[str | None] = mapped_column(Text(), nullable=True)
    authority_score: Mapped[float] = mapped_column(Float, default=0.5)
    embedding_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    source_metadata: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    market: Mapped[Market | None] = relationship(back_populates="evidence_items")


class ScenarioRunRecord(TimestampMixin, Base):
    __tablename__ = "scenario_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    run_type: Mapped[RunType] = mapped_column(SqlEnum(RunType), default=RunType.NORMAL)
    engine_probability: Mapped[float] = mapped_column(Float)
    market_probability: Mapped[float | None] = mapped_column(Float, nullable=True)
    delta: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence_band: Mapped[str] = mapped_column(String(32))
    flow_context: Mapped[str | None] = mapped_column(Text(), nullable=True)
    scenario_json: Mapped[dict[str, Any]] = mapped_column(JSON)
    critique_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    trace_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    counterfactual_override: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    models_used: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    market: Mapped[Market] = relationship(back_populates="scenario_runs")


class DailyLogRecord(TimestampMixin, Base):
    __tablename__ = "daily_logs"
    __table_args__ = (UniqueConstraint("market_id", "log_date", name="uq_daily_logs_market_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    market_id: Mapped[str] = mapped_column(ForeignKey("markets.id"), index=True)
    log_date: Mapped[date] = mapped_column(Date, index=True)
    p_market: Mapped[float] = mapped_column(Float)
    p_engine: Mapped[float] = mapped_column(Float)
    delta: Mapped[float] = mapped_column(Float)
    flow_signal_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    top_evidence_json: Mapped[list[str]] = mapped_column(JSON)
    scenario_summary: Mapped[str] = mapped_column(Text())

    market: Mapped[Market] = relationship(back_populates="daily_logs")
