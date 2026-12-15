from __future__ import annotations

import numpy as np
import pandas as pd

from app.simulation.engine import portfolio_paths, validate_weights


def regime_switching_simulation(
    returns: pd.DataFrame,
    states: np.ndarray,
    transition: np.ndarray,
    weights: list[float],
    *,
    paths: int = 2000,
    horizon: int = 21,
    initial_capital: float = 1_000_000,
    seed: int = 7,
    current_state: int | None = None,
    crisis_corr: float | None = None,
    rebalancing: str = "buy_and_hold",
) -> dict:
    """Sample next latent state, then a whole empirical asset-return row from that state."""
    x = returns.to_numpy(float)
    states = np.asarray(states, dtype=int)
    trans = np.asarray(transition, dtype=float)
    k = trans.shape[0]
    if trans.shape != (k, k) or np.any(trans < 0) or not np.allclose(trans.sum(axis=1), 1):
        raise ValueError("Transition matrix must be row-stochastic")
    if len(states) != len(x) or paths < 1 or horizon < 1:
        raise ValueError(
            "State observations must match returns and simulation dimensions be positive"
        )
    if initial_capital <= 0:
        raise ValueError("initial_capital must be positive")
    w = validate_weights(weights, x.shape[1])
    pools = [np.flatnonzero(states == s) for s in range(k)]
    if any(len(p) == 0 for p in pools):
        raise ValueError("Every regime must have training observations")
    rng = np.random.default_rng(seed)
    start = int(states[-1] if current_state is None else current_state)
    if not 0 <= start < k:
        raise ValueError("current_state outside transition matrix")
    draws = np.empty((paths, horizon, x.shape[1]))
    regime_paths = np.empty((paths, horizon), dtype=int)
    for p in range(paths):
        state = start
        for t in range(horizon):
            state = int(rng.choice(k, p=trans[state]))
            regime_paths[p, t] = state
            draws[p, t] = x[rng.choice(pools[state])]
    if crisis_corr is not None:
        if not -1 < crisis_corr < 1:
            raise ValueError("crisis_corr must be between -1 and 1")
        # Explicit sensitivity overlay: equicorrelation shocks are applied to demeaned vectors.
        d = x.shape[1]
        corr = np.full((d, d), crisis_corr)
        np.fill_diagonal(corr, 1)
        eig = np.linalg.eigvalsh(corr)
        if eig.min() <= 0:
            raise ValueError(
                "Requested crisis equicorrelation is not positive definite for this asset count"
            )
        std = np.std(x, axis=0, ddof=1)
        L = np.linalg.cholesky(corr * np.outer(std, std))
        independent = rng.standard_normal(draws.shape)
        draws = x.mean(axis=0) + independent @ L.T
    portfolio, values = portfolio_paths(draws, w, initial_capital, rebalancing)
    return {
        "portfolio_returns": portfolio,
        "portfolio_values": values,
        "terminal_values": values[:, -1],
        "regime_paths": regime_paths,
        "seed": seed,
        "crisis_correlation_sensitivity": crisis_corr,
        "rebalancing": rebalancing,
    }
