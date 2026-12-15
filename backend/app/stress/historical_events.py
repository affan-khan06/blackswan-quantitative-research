from __future__ import annotations

import numpy as np
import pandas as pd

from app.simulation.engine import portfolio_paths

# Event windows are explicit research conventions, not exchange-defined boundaries.
EVENTS = {
    "global_financial_crisis_2008": ("2008-09-15", "2009-03-09"),
    "covid_crash_2020": ("2020-02-19", "2020-03-23"),
    "global_tightening_2022": ("2022-01-03", "2022-12-30"),
    "india_election_2024": ("2024-06-03", "2024-06-05"),
}


def replay_event(
    returns: pd.DataFrame, weights: list[float], event: str, rebalancing: str = "buy_and_hold"
) -> dict:
    if event not in EVENTS:
        raise ValueError(f"Unknown event: {event}")
    w = pd.Series(weights, index=returns.columns, dtype=float)
    if len(w) != len(returns.columns) or (w < 0).any() or abs(w.sum() - 1) > 1e-8:
        raise ValueError("Long-only weights must match assets and sum to one")
    start, end = pd.Timestamp(EVENTS[event][0]), pd.Timestamp(EVENTS[event][1])
    window = returns.loc[(returns.index >= start) & (returns.index <= end)]
    if window.empty:
        raise ValueError(
            "No observed returns in this event window; verify asset history and calendar coverage"
        )
    portfolio_values, values = portfolio_paths(
        window.to_numpy()[None, :, :], weights, 1.0, rebalancing
    )
    portfolio = pd.Series(portfolio_values[0], index=window.index)
    wealth = np.concatenate(([1.0], values[0, 1:]))
    drawdown = wealth / np.maximum.accumulate(wealth) - 1
    return {
        "event": event,
        "window_start": start.date().isoformat(),
        "window_end": end.date().isoformat(),
        "observations": len(window),
        "observed_start": window.index.min().date().isoformat(),
        "observed_end": window.index.max().date().isoformat(),
        "portfolio_return": float(wealth[-1] - 1),
        "maximum_drawdown": float(drawdown.min()),
        "annualized_realized_volatility": float(portfolio.std(ddof=1) * (252**0.5))
        if len(portfolio) > 1
        else None,
        "asset_correlations": window.corr().to_dict(),
        "scenario_type": "historical_observation",
    }
