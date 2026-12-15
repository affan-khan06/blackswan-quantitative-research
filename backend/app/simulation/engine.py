from __future__ import annotations

from typing import Literal

import numpy as np
import pandas as pd

from app.research.covariance import covariance_factor


def validate_weights(
    weights: list[float] | np.ndarray, assets: int, *, tolerance: float = 1e-8
) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    if w.shape != (assets,) or not np.isfinite(w).all():
        raise ValueError("Weights must be finite and match the number of assets")
    if (w < 0).any() or not np.isclose(w.sum(), 1.0, atol=tolerance):
        raise ValueError("Long-only weights must be nonnegative and sum to one")
    return w


def portfolio_paths(
    asset_returns: np.ndarray,
    weights: list[float] | np.ndarray,
    initial_capital: float,
    rebalancing: Literal["buy_and_hold", "daily"] = "buy_and_hold",
) -> tuple[np.ndarray, np.ndarray]:
    """Aggregate asset simple returns under fixed units or daily target-weight rebalancing."""
    draws = np.asarray(asset_returns, dtype=float)
    if draws.ndim != 3 or not np.isfinite(draws).all() or (draws <= -1).any():
        raise ValueError(
            "Asset returns must be a finite paths × horizon × assets array above -100%"
        )
    if initial_capital <= 0 or rebalancing not in {"buy_and_hold", "daily"}:
        raise ValueError("Invalid capital or rebalancing assumption")
    w = validate_weights(weights, draws.shape[2])
    if rebalancing == "daily":
        period_returns = np.einsum("pth,h->pt", draws, w)
        values = initial_capital * np.cumprod(1 + period_returns, axis=1)
        values = np.column_stack([np.full(draws.shape[0], initial_capital), values])
    else:
        asset_growth = np.cumprod(1 + draws, axis=1)
        values = initial_capital * np.einsum("pth,h->pt", asset_growth, w)
        values = np.column_stack([np.full(draws.shape[0], initial_capital), values])
        period_returns = values[:, 1:] / values[:, :-1] - 1
    return period_returns, values


def simulate(
    returns: pd.DataFrame,
    weights: list[float],
    *,
    method: str = "gaussian",
    paths: int = 2000,
    horizon: int = 21,
    initial_capital: float = 1_000_000,
    seed: int = 7,
    block_size: int = 5,
    rebalancing: Literal["buy_and_hold", "daily"] = "buy_and_hold",
) -> dict:
    if paths < 1 or horizon < 1 or initial_capital <= 0:
        raise ValueError("paths, horizon, and initial_capital must be positive")
    x = returns.to_numpy(dtype=float)
    if x.ndim != 2 or x.shape[0] < 2 or not np.isfinite(x).all():
        raise ValueError("Returns must contain at least two complete observations")
    w = validate_weights(weights, x.shape[1])
    rng = np.random.default_rng(seed)
    if method == "gaussian":
        factor = covariance_factor(x)
        shocks = rng.standard_normal((paths, horizon, x.shape[1])) @ factor.cholesky.T
        draws = x.mean(axis=0) + shocks
        cov_adjustment = factor.adjustment
    elif method in {"historical_bootstrap", "block_bootstrap"}:
        if method == "historical_bootstrap":
            idx = rng.integers(0, len(x), size=(paths, horizon))
        else:
            if block_size < 1:
                raise ValueError("block_size must be positive")
            if block_size > len(x):
                raise ValueError("block_size cannot exceed available return observations")
            blocks = (horizon + block_size - 1) // block_size
            starts = rng.integers(0, max(1, len(x) - block_size + 1), size=(paths, blocks))
            idx = np.concatenate(
                [starts[:, j, None] + np.arange(block_size) for j in range(blocks)], axis=1
            )[:, :horizon] % len(x)
        draws = x[idx]
        cov_adjustment = 0.0
    else:
        raise ValueError(f"Unsupported simulation method: {method}")
    portfolio_returns, values = portfolio_paths(draws, w, initial_capital, rebalancing)
    return {
        "method": method,
        "seed": seed,
        "paths": paths,
        "horizon": horizon,
        "portfolio_returns": portfolio_returns,
        "portfolio_values": values,
        "terminal_values": values[:, -1],
        "covariance_adjustment": cov_adjustment,
        "annualization_sessions": 252,
        "rebalancing": rebalancing,
    }
