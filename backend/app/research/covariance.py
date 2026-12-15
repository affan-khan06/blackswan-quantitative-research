from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class CovarianceFactor:
    covariance: np.ndarray
    cholesky: np.ndarray
    adjustment: float
    min_eigenvalue_before: float


def covariance_factor(
    returns: pd.DataFrame | np.ndarray, *, allow_jitter: bool = False, max_jitter: float = 1e-8
) -> CovarianceFactor:
    x = np.asarray(returns, dtype=float)
    if x.ndim != 2 or x.shape[0] < 2 or not np.isfinite(x).all():
        raise ValueError("Need at least two complete finite return observations")
    cov = np.atleast_2d(np.cov(x, rowvar=False, ddof=1))
    cov = (cov + cov.T) / 2
    eig = np.linalg.eigvalsh(cov)
    before = float(eig.min())
    adjustment = 0.0
    try:
        chol = np.linalg.cholesky(cov)
    except np.linalg.LinAlgError:
        if not allow_jitter:
            raise ValueError("Covariance is not positive definite; request explicit stabilization")
        adjustment = max(-before + np.finfo(float).eps, max_jitter)
        if adjustment > max_jitter:
            raise ValueError(
                f"Required jitter {adjustment:g} exceeds configured maximum {max_jitter:g}"
            )
        cov = cov + adjustment * np.eye(cov.shape[0])
        chol = np.linalg.cholesky(cov)
    return CovarianceFactor(cov, chol, adjustment, before)
