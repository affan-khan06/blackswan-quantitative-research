from __future__ import annotations

import numpy as np
import pandas as pd


def trailing_features(
    returns: pd.DataFrame, *, volatility_window: int = 21, correlation_window: int = 63
) -> dict[str, pd.DataFrame]:
    """Causal trailing features; the value at t uses no observation after t."""
    if returns.empty or returns.isna().any().any() or not np.isfinite(returns.to_numpy()).all():
        raise ValueError("Feature engineering requires complete finite returns")
    if volatility_window < 2 or correlation_window < 2:
        raise ValueError("Rolling windows must be at least two sessions")
    vol = returns.rolling(volatility_window, min_periods=volatility_window).std(ddof=1) * np.sqrt(
        252
    )
    abs_returns = returns.abs()
    rolling_means = returns.rolling(volatility_window, min_periods=volatility_window).mean()
    correlation = {
        symbol: returns.rolling(correlation_window, min_periods=correlation_window).corr(
            returns.mean(axis=1)
        )
        for symbol in returns.columns
    }
    return {
        "rolling_volatility_annualized": vol,
        "absolute_returns": abs_returns,
        "rolling_mean": rolling_means,
        "rolling_correlation_to_equal_weight_market": pd.DataFrame(correlation),
    }
