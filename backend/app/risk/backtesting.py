from __future__ import annotations

import numpy as np
from scipy.stats import chi2


def kupiec_test(exceptions: int, observations: int, confidence: float = 0.95) -> dict:
    if observations < 1 or not 0 <= exceptions <= observations or not 0 < confidence < 1:
        raise ValueError("Invalid counts or confidence")
    p0 = 1 - confidence
    phat = exceptions / observations

    def ll(p):
        p = min(max(p, 1e-15), 1 - 1e-15)
        return exceptions * np.log(p) + (observations - exceptions) * np.log(1 - p)

    statistic = float(-2 * (ll(p0) - ll(phat)))
    return {
        "test": "Kupiec POF",
        "statistic": statistic,
        "p_value": float(chi2.sf(statistic, 1)),
        "exceptions": exceptions,
        "observations": observations,
        "expected_exceptions": observations * p0,
        "exception_rate": phat,
        "confidence": confidence,
    }


def christoffersen_test(exception_flags: np.ndarray) -> dict:
    e = np.asarray(exception_flags, dtype=int)
    if e.ndim != 1 or len(e) < 2 or not np.isin(e, [0, 1]).all():
        raise ValueError("Provide at least two binary exception observations")
    n00 = int(np.sum((e[:-1] == 0) & (e[1:] == 0)))
    n01 = int(np.sum((e[:-1] == 0) & (e[1:] == 1)))
    n10 = int(np.sum((e[:-1] == 1) & (e[1:] == 0)))
    n11 = int(np.sum((e[:-1] == 1) & (e[1:] == 1)))

    def loglik(a, b):
        p = a / (a + b) if a + b else 0.0
        p = min(max(p, 1e-15), 1 - 1e-15)
        return a * np.log(p) + b * np.log(1 - p)

    lr_ind = -2 * (loglik(n01 + n11, n00 + n10) - loglik(n01, n00) - loglik(n11, n10))
    return {
        "test": "Christoffersen independence",
        "statistic": float(lr_ind),
        "p_value": float(chi2.sf(lr_ind, 1)),
        "transitions": {"n00": n00, "n01": n01, "n10": n10, "n11": n11},
    }


def rolling_historical_var(
    portfolio_returns: np.ndarray, *, window: int = 252, confidence: float = 0.95
) -> dict:
    r = np.asarray(portfolio_returns, dtype=float)
    if r.ndim != 1 or len(r) <= window or not np.isfinite(r).all() or not 0 < confidence < 1:
        raise ValueError("Need finite 1D returns longer than the training window")
    losses = -r
    forecasts = np.array(
        [np.quantile(losses[t - window : t], confidence) for t in range(window, len(r))]
    )
    realized = losses[window:]
    flags = realized > forecasts
    return {
        "start_index": window,
        "var": forecasts.tolist(),
        "realized_losses": realized.tolist(),
        "exception_flags": flags.astype(int).tolist(),
        "kupiec": kupiec_test(int(flags.sum()), len(flags), confidence),
        "christoffersen": christoffersen_test(flags.astype(int)) if len(flags) >= 2 else None,
        "backtest_observations": len(flags),
        "confidence": confidence,
        "training_window": window,
    }
