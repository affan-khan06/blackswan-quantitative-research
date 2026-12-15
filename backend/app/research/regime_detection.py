from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.special import logsumexp
from sklearn.preprocessing import StandardScaler


@dataclass
class RegimeModel:
    model: object
    scaler: StandardScaler
    state_to_label: dict[int, str]
    transition: list[list[float]]
    state_volatility: dict[str, float]
    warnings: list[str]
    feature_columns: list[str]

    def infer(
        self, features: pd.DataFrame, initial_probabilities: np.ndarray | None = None
    ) -> pd.DataFrame:
        if features.empty:
            raise ValueError("At least one feature observation is required")
        x = self.scaler.transform(features[self.feature_columns])
        # Forward filtering only: smoothed posterior probabilities use future test data.
        emissions = self.model._compute_log_likelihood(x)
        with np.errstate(divide="ignore"):
            log_start = np.log(self.model.startprob_)
            log_transition = np.log(self.model.transmat_)
        if initial_probabilities is not None:
            initial = np.asarray(initial_probabilities, dtype=float)
            if (
                initial.shape != (self.model.n_components,)
                or not np.isfinite(initial).all()
                or (initial < 0).any()
                or not np.isclose(initial.sum(), 1)
            ):
                raise ValueError("initial_probabilities must be a valid state probability vector")
            with np.errstate(divide="ignore"):
                log_start = np.log(initial)
        log_alpha = np.empty_like(emissions)
        log_alpha[0] = log_start + emissions[0]
        log_alpha[0] -= logsumexp(log_alpha[0])
        for t in range(1, len(emissions)):
            log_alpha[t] = emissions[t] + logsumexp(
                log_alpha[t - 1][:, None] + log_transition, axis=0
            )
            log_alpha[t] -= logsumexp(log_alpha[t])
        probs = np.exp(log_alpha)
        states = np.argmax(probs, axis=1)
        labels = [self.state_to_label[int(i)] for i in states]
        return pd.DataFrame(
            {
                "state": states,
                "regime": labels,
                **{f"probability_state_{i}": probs[:, i] for i in range(probs.shape[1])},
            },
            index=features.index,
        )


def regime_features(market_returns: pd.Series, window: int = 21) -> pd.DataFrame:
    r = market_returns.astype(float)
    return pd.DataFrame(
        {
            "market_return": r,
            "rolling_volatility": r.rolling(window, min_periods=window).std(),
            "absolute_return": r.abs(),
        }
    ).dropna()


def fit_regimes(features: pd.DataFrame, *, states: int = 3, seed: int = 7) -> RegimeModel:
    if states != 3:
        raise ValueError("BLACKSWAN regime model currently requires three states")
    if len(features) < max(100, states * 20) or features.isna().any().any():
        raise ValueError("Insufficient complete feature observations for regime fitting")
    try:
        from hmmlearn.hmm import GaussianHMM
    except ImportError as exc:
        raise RuntimeError("Install the optional 'hmmlearn' dependency to fit regimes") from exc
    scaler = StandardScaler().fit(features)
    scaled = scaler.transform(features)
    model = GaussianHMM(
        n_components=states, covariance_type="full", n_iter=200, random_state=seed, tol=1e-4
    ).fit(scaled)
    raw = model.predict(scaled)
    vol = {i: float(features.loc[raw == i, "rolling_volatility"].mean()) for i in range(states)}
    ordered = sorted(vol, key=vol.get)
    names = ["low_volatility", "normal", "high_volatility"]
    state_to_label = {state: names[pos] for pos, state in enumerate(ordered)}
    occupancy = np.bincount(raw, minlength=states) / len(raw)
    warnings = []
    if not model.monitor_.converged:
        warnings.append("HMM training did not converge")
    if (occupancy < 0.03).any():
        warnings.append("At least one inferred regime has less than 3% training occupancy")
    if not np.isfinite(model.transmat_).all() or (model.transmat_ < 0).any():
        warnings.append("Transition matrix contains invalid probabilities")
    labeled_vol = {state_to_label[i]: vol[i] for i in vol}
    return RegimeModel(
        model,
        scaler,
        state_to_label,
        model.transmat_.tolist(),
        labeled_vol,
        warnings,
        list(features.columns),
    )


def regime_duration_summary(labels: pd.Series) -> dict[str, dict[str, float]]:
    if labels.empty:
        return {}
    groups = labels.ne(labels.shift()).cumsum()
    spells = pd.DataFrame({"regime": labels, "spell": groups}).groupby(["regime", "spell"]).size()
    return {
        str(regime): {
            "mean_sessions": float(lengths.mean()),
            "median_sessions": float(lengths.median()),
            "spells": len(lengths),
        }
        for regime, lengths in spells.groupby(level=0)
    }
