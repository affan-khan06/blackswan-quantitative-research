from __future__ import annotations

import numpy as np


def apply_shocks(weights: np.ndarray, shocks: np.ndarray, capital: float) -> dict:
    w, s = np.asarray(weights, float), np.asarray(shocks, float)
    if w.ndim != 1 or s.shape != w.shape or not np.isfinite(w).all() or not np.isfinite(s).all():
        raise ValueError("Weights and shocks must be matching finite vectors")
    if (w < 0).any() or not np.isclose(w.sum(), 1) or capital <= 0 or (s <= -1).any():
        raise ValueError(
            "Long-only normalized weights, positive capital and shocks > -100% required"
        )
    asset_pnl = capital * w * s
    return {
        "portfolio_return": float(w @ s),
        "portfolio_pnl": float(asset_pnl.sum()),
        "stressed_value": float(capital + asset_pnl.sum()),
        "asset_pnl": asset_pnl.tolist(),
        "scenario_type": "hypothetical",
    }
