import numpy as np
import pandas as pd
import pytest

from app.data.preprocessing import aligned_returns
from app.data.validation import validate_ohlcv
from app.research.covariance import covariance_factor
from app.risk.backtesting import rolling_historical_var
from app.risk.metrics import (
    expected_shortfall,
    parametric_var,
    risk_summary,
    value_at_risk,
    volatility_contributions,
)
from app.simulation.engine import portfolio_paths, simulate, validate_weights


def sample_returns():
    return pd.DataFrame({"A": [0.01, -0.02, 0.005, 0.003], "B": [0.004, 0.01, -0.003, 0.002]})


def test_adjusted_returns_and_common_dates():
    a = pd.DataFrame(
        {
            "date": pd.date_range("2024-01-01", periods=3),
            "close": [10, 11, 12],
            "adjusted_close": [10, 11, 12],
        }
    )
    out = aligned_returns({"A": a}, method="simple")
    assert out.shape == (2, 1)
    assert out.iloc[0, 0] == pytest.approx(0.1)


def test_covariance_factor_and_gaussian_simulation_reproducible():
    x = sample_returns()
    assert covariance_factor(x).cholesky.shape == (2, 2)
    left = simulate(x, [0.5, 0.5], paths=100, horizon=4, seed=12)
    right = simulate(x, [0.5, 0.5], paths=100, horizon=4, seed=12)
    assert left["portfolio_values"].shape == (100, 5)
    np.testing.assert_array_equal(left["terminal_values"], right["terminal_values"])


def test_bootstraps_and_risk_contributions_reconcile():
    x = sample_returns()
    output = simulate(
        x, [0.4, 0.6], method="block_bootstrap", paths=100, horizon=7, seed=1, block_size=3
    )
    assert output["portfolio_returns"].shape == (100, 7)
    rc = volatility_contributions(np.array([0.4, 0.6]), x.cov().to_numpy())
    assert rc.sum() == pytest.approx(
        np.sqrt(np.array([0.4, 0.6]) @ x.cov().to_numpy() @ np.array([0.4, 0.6]))
    )


def test_var_es_and_weight_validation():
    losses = np.arange(1, 101, dtype=float)
    assert value_at_risk(losses, 0.95) == pytest.approx(95.05)
    assert expected_shortfall(losses, 0.95) >= value_at_risk(losses, 0.95)
    with pytest.raises(ValueError):
        validate_weights([0.6, 0.6], 2)


def test_market_data_validation_catches_duplicate():
    frame = pd.DataFrame(
        {
            "date": ["2024-01-01", "2024-01-01"],
            "symbol": ["A", "A"],
            "exchange": ["NSE", "NSE"],
            "open": [10, 10],
            "high": [12, 12],
            "low": [9, 9],
            "close": [11, 11],
        }
    )
    assert not validate_ohlcv(frame).valid


def test_drawdown_summary_and_loss_threshold():
    terminal = np.array([110.0, 80.0, 100.0])
    values = np.array([[100, 110], [100, 80], [100, 100]], dtype=float)
    result = risk_summary(100, terminal, 0.95, values=values, loss_threshold=10)
    assert result["maximum_drawdown"] == pytest.approx(-0.2)
    assert result["probability_exceeding_loss_threshold"] == pytest.approx(1 / 3)


def test_rolling_var_is_chronological_and_reports_exceptions():
    returns = np.array([0.01, -0.02, 0.005, 0.004, -0.03, 0.02, 0.01, -0.01, 0.005, 0.002])
    result = rolling_historical_var(returns, window=5, confidence=0.8)
    assert result["backtest_observations"] == 5
    assert len(result["var"]) == 5
    assert result["kupiec"]["observations"] == 5
    assert result["christoffersen"]["test"] == "Christoffersen independence"


def test_parametric_var_and_hypothetical_shock_conventions():
    from app.stress.hypothetical import apply_shocks

    result = parametric_var(np.array([0.01, -0.01, 0.005, -0.005]), 1000, 0.95, 2)
    assert result["var"] > 0
    assert result["expected_shortfall"] > result["var"]
    stress = apply_shocks(np.array([0.25, 0.75]), np.array([-0.1, -0.2]), 1000)
    assert stress["portfolio_return"] == pytest.approx(-0.175)
    assert stress["stressed_value"] == pytest.approx(825)


def test_rebalancing_conventions_produce_distinct_wealth_paths():
    returns = np.array([[[1.0, -0.5], [0.0, 1.0]]])
    buy_hold_returns, buy_hold_values = portfolio_paths(returns, [0.5, 0.5], 100)
    daily_returns, daily_values = portfolio_paths(returns, [0.5, 0.5], 100, "daily")
    assert buy_hold_values[0, -1] == pytest.approx(150)
    assert daily_values[0, -1] == pytest.approx(187.5)
    assert buy_hold_returns.shape == daily_returns.shape == (1, 2)


def test_historical_event_replay_includes_initial_peak():
    from app.stress.historical_events import replay_event

    index = pd.to_datetime(["2020-02-20", "2020-02-21"])
    returns = pd.DataFrame({"A": [-0.2, 0.1]}, index=index)
    result = replay_event(returns, [1.0], "covid_crash_2020")
    assert result["maximum_drawdown"] == pytest.approx(-0.2)
    assert result["portfolio_return"] == pytest.approx(-0.12)


def test_analytics_drawdown_includes_initial_wealth_peak():
    from app.research.analytics import summarize_returns

    result = summarize_returns(pd.DataFrame({"A": [-0.2, 0.1]}))
    assert result["max_drawdown"]["A"] == pytest.approx(-0.2)
