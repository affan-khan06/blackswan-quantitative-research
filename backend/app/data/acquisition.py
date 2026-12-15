from __future__ import annotations

import hashlib
from pathlib import Path

import pandas as pd

from .validation import validate_ohlcv


def import_csv(
    path: str | Path,
    *,
    source: str,
    symbol: str,
    exchange: str,
    date_column: str = "Date",
    retrieved_at: str | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Import an authorized CSV; raw bytes remain untouched at caller's path."""
    source_path = Path(path)
    raw = source_path.read_bytes()
    frame = pd.read_csv(source_path)
    aliases = {
        "Open": "open",
        "High": "high",
        "Low": "low",
        "Close": "close",
        "Adj Close": "adjusted_close",
        "Adjusted Close": "adjusted_close",
        "Volume": "volume",
    }
    frame = frame.rename(columns=aliases)
    if date_column not in frame.columns and "date" not in frame.columns:
        raise ValueError(f"Date column {date_column!r} not found")
    frame = frame.rename(columns={date_column: "date"})
    frame["symbol"] = symbol.strip().upper()
    frame["exchange"] = exchange.strip().upper()
    frame["source"] = source
    retrieved = pd.Timestamp(retrieved_at) if retrieved_at else pd.Timestamp.now(tz="UTC")
    frame["retrieved_at"] = retrieved.isoformat()
    report = validate_ohlcv(frame)
    if not report.valid:
        raise ValueError("Dataset validation failed: " + "; ".join(report.issues))
    frame["date"] = pd.to_datetime(frame["date"]).dt.tz_localize(None).dt.normalize()
    frame = frame.sort_values("date").reset_index(drop=True)
    return frame, {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "source_file": source_path.name,
        "source": source,
        "retrieved_at": retrieved.isoformat(),
        "validation_status": "valid",
        "observation_count": len(frame),
        "observed_start": frame.date.min().date().isoformat(),
        "observed_end": frame.date.max().date().isoformat(),
        "missing_session_pct": None,
        "calendar_coverage": "not assessed; authoritative NSE sessions not supplied",
        "missing_values": report.missing_values,
        "adjustment_field": "adjusted_close" if "adjusted_close" in frame else None,
        "issues": report.issues,
    }
