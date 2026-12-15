from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

REQUIRED = ["date", "symbol", "exchange", "open", "high", "low", "close"]
PRICE_COLUMNS = ["open", "high", "low", "close"]


@dataclass
class ValidationReport:
    valid: bool
    row_count: int
    duplicate_count: int
    missing_values: dict[str, int]
    issues: list[str]


def validate_ohlcv(frame: pd.DataFrame) -> ValidationReport:
    issues: list[str] = []
    missing_columns = [c for c in REQUIRED if c not in frame.columns]
    if missing_columns:
        return ValidationReport(False, len(frame), 0, {}, [f"Missing columns: {missing_columns}"])
    data = frame.copy()
    data["date"] = pd.to_datetime(data["date"], errors="coerce").dt.normalize()
    if data["date"].isna().any():
        issues.append(f"{int(data['date'].isna().sum())} rows have invalid dates")
    key = ["symbol", "exchange", "date"]
    duplicates = int(data.duplicated(key, keep=False).sum())
    if duplicates:
        issues.append(f"{duplicates} rows belong to duplicate instrument/session keys")
    for col in PRICE_COLUMNS + (["adjusted_close"] if "adjusted_close" in data else []):
        data[col] = pd.to_numeric(data[col], errors="coerce")
        invalid = (
            (data[col].isna() | (data[col] <= 0))
            if col != "adjusted_close"
            else (data[col].notna() & (data[col] <= 0))
        )
        if invalid.any():
            issues.append(f"{int(invalid.sum())} rows have non-positive or invalid {col}")
    bad_ohlc = (data["high"] < data[["open", "low", "close"]].max(axis=1)) | (
        data["low"] > data[["open", "high", "close"]].min(axis=1)
    )
    if bad_ohlc.any():
        issues.append(f"{int(bad_ohlc.sum())} rows violate OHLC high/low ordering")
    if "volume" in data:
        volume = pd.to_numeric(data["volume"], errors="coerce")
        bad_volume = volume.notna() & (volume < 0)
        if bad_volume.any():
            issues.append(f"{int(bad_volume.sum())} rows have negative volume")
    missing = {str(k): int(v) for k, v in data.isna().sum().items() if v}
    return ValidationReport(not issues, len(data), duplicates, missing, issues)
