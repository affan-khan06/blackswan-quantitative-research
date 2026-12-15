from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import JSON, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from .session import Base


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC)
    )
    assets: Mapped[list] = mapped_column(JSON)
    weights: Mapped[list] = mapped_column(JSON)
    data_start: Mapped[str] = mapped_column(String(32))
    data_end: Mapped[str] = mapped_column(String(32))
    data_observations: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(64))
    paths: Mapped[int] = mapped_column(Integer)
    horizon: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float)
    seed: Mapped[int] = mapped_column(Integer)
    initial_capital: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(32), default="0.1.0")
    model_configuration: Mapped[dict] = mapped_column(JSON, default=dict)
    result: Mapped[dict] = mapped_column(JSON)
    provenance: Mapped[dict] = mapped_column(JSON)
