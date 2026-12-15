from __future__ import annotations

import pandas as pd


def aligned_returns(
    frames: dict[str, pd.DataFrame], *, adjusted: bool = True, method: str = "simple"
) -> pd.DataFrame:
    """Compute per-asset consecutive-observation returns, then retain common dates."""
    if method not in {"log", "simple"}:
        raise ValueError("method must be 'log' or 'simple'")
    series = {}
    for symbol, frame in frames.items():
        price_col = "adjusted_close" if adjusted and "adjusted_close" in frame else "close"
        p = frame.set_index(pd.to_datetime(frame.date))[price_col].astype(float).sort_index()
        if p.index.has_duplicates or p.isna().any() or (p <= 0).any():
            raise ValueError(f"Invalid price series for {symbol}")
        returns = (
            p.pct_change(fill_method=None)
            if method == "simple"
            else (p / p.shift(1)).map(
                lambda x: __import__("numpy").log(x) if pd.notna(x) else float("nan")
            )
        )
        series[symbol] = returns.rename(symbol)
    panel = pd.concat(series.values(), axis=1, join="inner").dropna()
    if panel.empty:
        raise ValueError("No common return observations across selected assets")
    if method == "simple" and (panel <= -1).any().any():
        raise ValueError("Simple returns must be greater than -100%")
    return panel
