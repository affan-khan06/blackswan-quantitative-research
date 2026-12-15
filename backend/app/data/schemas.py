from __future__ import annotations

from datetime import UTC, date, datetime

from pydantic import BaseModel, ConfigDict, Field


class MarketFrame(BaseModel):
    """Validated daily OHLCV record. Nullable fields reflect source coverage."""

    model_config = ConfigDict(extra="forbid")
    symbol: str = Field(min_length=1)
    exchange: str = Field(min_length=1)
    session_date: date
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    adjusted_close: float | None = Field(default=None, gt=0)
    volume: float | None = Field(default=None, ge=0)
    source: str = Field(min_length=1)
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class DatasetManifest(BaseModel):
    symbol: str
    exchange: str
    requested_start: date | None = None
    requested_end: date | None = None
    observed_start: date
    observed_end: date
    observation_count: int = Field(ge=1)
    source: str
    retrieved_at: datetime
    missing_session_pct: float | None = Field(default=None, ge=0, le=100)
    adjustment_field: str | None
    validation_status: str
    sha256: str
    issues: list[str] = Field(default_factory=list)
