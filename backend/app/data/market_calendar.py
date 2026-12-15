from __future__ import annotations

import pandas as pd


def expected_session_gaps(
    dates: pd.Series, expected_sessions: pd.DatetimeIndex | None = None
) -> list[str]:
    """Report absent expected sessions. Caller supplies authoritative calendar dates."""
    observed = pd.DatetimeIndex(pd.to_datetime(dates).normalize().unique())
    if expected_sessions is None:
        # Weekdays are a diagnostic only, not an NSE holiday calendar.
        expected_sessions = pd.date_range(observed.min(), observed.max(), freq="B")
    missing = expected_sessions.difference(observed)
    return [x.date().isoformat() for x in missing]
