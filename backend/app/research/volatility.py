from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass
class GarchResult:
    converged: bool
    message: str
    omega: float
    alpha: float
    beta: float
    persistence: float
    covariance_stationary: bool
    conditional_volatility: list[float]
    rolling_volatility_21d: list[float]
    forecast_volatility: list[float]
    observations: int
    warnings: list[str]


def fit_garch11(returns: pd.Series, forecast_horizon: int = 21) -> GarchResult:
    """Fit zero-mean GARCH(1,1) to decimal returns; arch internally scales by 100."""
    if forecast_horizon < 1 or returns.dropna().shape[0] < 100:
        raise ValueError("GARCH(1,1) requires at least 100 observations and positive horizon")
    try:
        from arch import arch_model
    except ImportError as exc:
        raise RuntimeError("Install the optional 'arch' dependency to fit GARCH") from exc
    clean = returns.astype(float).dropna()
    if not np.isfinite(clean).all():
        raise ValueError("Returns must be finite")
    fit = arch_model(clean * 100, mean="Zero", vol="GARCH", p=1, q=1, rescale=False).fit(disp="off")
    params = fit.params
    omega, alpha, beta = float(params["omega"]), float(params["alpha[1]"]), float(params["beta[1]"])
    persistence = alpha + beta
    if omega <= 0 or alpha < 0 or beta < 0:
        raise ValueError("Estimated GARCH parameters violate nonnegative variance constraints")
    warnings = []
    if fit.convergence_flag != 0:
        warnings.append("GARCH optimizer did not converge")
    if persistence >= 1:
        warnings.append("Estimated persistence is not covariance stationary (alpha + beta >= 1)")
    forecast = fit.forecast(horizon=forecast_horizon, reindex=False).variance.iloc[-1].to_numpy()
    rolling = clean.rolling(21).std(ddof=1).tolist()
    return GarchResult(
        bool(fit.convergence_flag == 0),
        str(fit.optimization_result.message),
        omega / 10000,
        alpha,
        beta,
        persistence,
        persistence < 1,
        (fit.conditional_volatility / 100).tolist(),
        rolling,
        (np.sqrt(forecast) / 100).tolist(),
        len(clean),
        warnings,
    )
