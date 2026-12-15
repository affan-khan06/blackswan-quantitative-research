from __future__ import annotations

import numpy as np
from scipy.stats import norm


def value_at_risk(losses: np.ndarray, confidence: float = 0.95) -> float:
    x = np.asarray(losses, dtype=float)
    if x.size == 0 or not np.isfinite(x).all() or not 0 < confidence < 1:
        raise ValueError("Finite nonempty losses and confidence in (0,1) are required")
    return float(np.quantile(x, confidence, method="linear"))


def expected_shortfall(losses: np.ndarray, confidence: float = 0.95) -> float:
    x = np.asarray(losses, dtype=float)
    q = value_at_risk(x, confidence)
    tail = x[x >= q]
    return float(tail.mean())


def parametric_var(
    returns: np.ndarray, capital: float, confidence: float = 0.95, horizon: int = 1
) -> dict:
    """Gaussian i.i.d. horizon VaR/ES using arithmetic daily portfolio returns."""
    x = np.asarray(returns, dtype=float)
    if x.ndim != 1 or len(x) < 2 or not np.isfinite(x).all() or capital <= 0 or horizon < 1:
        raise ValueError("Need two finite returns, positive capital and horizon")
    if not 0 < confidence < 1:
        raise ValueError("confidence must be in (0,1)")
    mean = float(x.mean()) * horizon
    sigma = float(x.std(ddof=1)) * np.sqrt(horizon)
    z = float(norm.ppf(confidence))
    es = capital * (-mean + sigma * norm.pdf(z) / (1 - confidence))
    return {
        "var": float(capital * (-mean + z * sigma)),
        "expected_shortfall": float(es),
        "confidence": confidence,
        "horizon_sessions": horizon,
        "assumption": "Gaussian arithmetic returns with i.i.d. daily increments",
    }


def volatility_contributions(weights: np.ndarray, covariance: np.ndarray) -> np.ndarray:
    w = np.asarray(weights, dtype=float)
    cov = np.asarray(covariance, dtype=float)
    variance = float(w @ cov @ w)
    if variance <= 0:
        raise ValueError("Portfolio variance must be positive")
    return w * (cov @ w) / np.sqrt(variance)


def risk_summary(
    initial: float,
    terminal: np.ndarray,
    confidence: float = 0.95,
    *,
    values: np.ndarray | None = None,
    loss_threshold: float | None = None,
) -> dict:
    terminal = np.asarray(terminal, dtype=float)
    if initial <= 0 or not np.isfinite(terminal).all():
        raise ValueError("Capital and terminal values must be finite and positive")
    losses = initial - terminal
    out = {
        "var": value_at_risk(losses, confidence),
        "expected_shortfall": expected_shortfall(losses, confidence),
        "expected_terminal_value": float(terminal.mean()),
        "median_terminal_value": float(np.median(terminal)),
        "probability_negative_return": float(np.mean(terminal < initial)),
        "confidence": confidence,
        "losses": losses,
    }
    if loss_threshold is not None:
        out["probability_exceeding_loss_threshold"] = float(np.mean(losses > loss_threshold))
    if values is not None:
        paths = np.asarray(values, dtype=float)
        if paths.ndim != 2 or paths.shape[0] != len(terminal) or not np.isfinite(paths).all():
            raise ValueError("values must be a finite path matrix matching terminal outcomes")
        drawdowns = paths / np.maximum.accumulate(paths, axis=1) - 1
        out["maximum_drawdown"] = float(drawdowns.min())
    return out
