from __future__ import annotations

import numpy as np
import pandas as pd

TRADING_DAYS = 252


def summarize_returns(returns: pd.DataFrame, *, risk_free_annual: float = 0.0) -> dict:
    if returns.empty or returns.isna().any().any():
        raise ValueError("Returns must be non-empty and complete")
    daily_rf = (1 + risk_free_annual) ** (1 / TRADING_DAYS) - 1
    vol = returns.std(ddof=1)
    excess = returns - daily_rf
    downside = np.minimum(excess.to_numpy(), 0.0)
    wealth = (1 + returns).cumprod()
    drawdown = wealth / wealth.cummax().clip(lower=1.0) - 1
    return {
        "annualized_return": (returns.mean() * TRADING_DAYS).to_dict(),
        "annualized_volatility": (vol * np.sqrt(TRADING_DAYS)).to_dict(),
        "rolling_volatility_21d": (returns.rolling(21).std(ddof=1) * np.sqrt(TRADING_DAYS)).to_dict(
            "list"
        ),
        "covariance": (returns.cov() * TRADING_DAYS).to_dict(),
        "correlation": returns.corr().to_dict(),
        "skewness": returns.skew().to_dict(),
        "excess_kurtosis": returns.kurt().to_dict(),
        "max_drawdown": drawdown.min().to_dict(),
        "sharpe": (excess.mean() / vol * np.sqrt(TRADING_DAYS))
        .replace([np.inf, -np.inf], np.nan)
        .to_dict(),
        "sortino": (
            excess.mean()
            * TRADING_DAYS
            / (
                pd.Series(np.sqrt((downside**2).mean(axis=0)), index=returns.columns)
                * np.sqrt(TRADING_DAYS)
            )
        )
        .replace([np.inf, -np.inf], np.nan)
        .to_dict(),
        "observations": len(returns),
        "annualization_sessions": TRADING_DAYS,
    }
