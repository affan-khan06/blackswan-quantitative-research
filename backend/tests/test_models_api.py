import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

import app.api.main as api_module
from app.data.acquisition import import_csv
from app.research.regime_detection import fit_regimes
from app.research.volatility import fit_garch11


def test_garch_converges_and_returns_volatility_forecast():
    rng = np.random.default_rng(3)
    returns = pd.Series(rng.normal(0, 0.01, 500))
    fit = fit_garch11(returns, forecast_horizon=5)
    assert fit.observations == 500
    assert len(fit.forecast_volatility) == 5
    assert all(v > 0 for v in fit.forecast_volatility)


def test_hmm_labels_by_volatility_and_filters_without_future_smoothing():
    rng = np.random.default_rng(11)
    values = np.r_[rng.normal(0, 0.003, 250), rng.normal(0, 0.01, 250), rng.normal(0, 0.03, 250)]
    features = pd.DataFrame(
        {
            "market_return": values,
            "rolling_volatility": pd.Series(values).rolling(21, min_periods=1).std().fillna(0.001),
            "absolute_return": np.abs(values),
        }
    )
    model = fit_regimes(features, seed=4)
    assert model.state_to_label.keys() == {0, 1, 2}
    ordered = [model.state_volatility[k] for k in ("low_volatility", "normal", "high_volatility")]
    assert ordered == sorted(ordered)
    test_features = features.tail(30).copy()
    first = model.infer(test_features.iloc[:10])
    extended = test_features.copy()
    extended.iloc[10:, 0] = 0.8
    second = model.infer(extended).iloc[:10]
    np.testing.assert_allclose(
        first.filter(like="probability").to_numpy(), second.filter(like="probability").to_numpy()
    )
    probability_columns = [c for c in first.columns if c.startswith("probability_state_")]
    prior = first[probability_columns].iloc[-1].to_numpy()
    suffix = model.infer(test_features.iloc[10:], initial_probabilities=prior)
    np.testing.assert_allclose(
        model.infer(test_features)[probability_columns].iloc[10:].to_numpy(),
        suffix[probability_columns].to_numpy(),
    )


def test_api_health_and_weight_validation():
    assert api_module.health()["status"] == "ok"
    with pytest.raises(ValidationError):
        api_module.SimulationRequest(symbols=["AAA", "BBB"], weights=[0.7, 0.7], paths=100)


def test_csv_to_api_simulation_workflow(tmp_path):
    previous_dir = api_module.DATA_DIR
    previous_data = api_module.datasets.copy()
    previous_manifests = api_module.manifests.copy()
    api_module.DATA_DIR = tmp_path
    api_module.datasets.clear()
    api_module.manifests.clear()
    try:
        rows = []
        price = 100.0
        for i, day in enumerate(pd.date_range("2024-01-01", periods=60, freq="B")):
            price *= 1 + (0.004 if i % 3 else -0.006)
            rows.append(
                {
                    "Date": day.strftime("%Y-%m-%d"),
                    "Open": price,
                    "High": price + 0.4,
                    "Low": price - 0.4,
                    "Close": price,
                    "Adj Close": price,
                    "Volume": 1000 + i,
                }
            )
        raw_path = tmp_path / "workflow.csv"
        pd.DataFrame(rows).to_csv(raw_path, index=False)
        frame, manifest = import_csv(
            raw_path, source="test-owned deterministic fixture", symbol="WORKFLOW", exchange="NSE"
        )
        api_module._store_dataset("WORKFLOW", "NSE", frame, manifest)
        api_module.initialize()
        job_id = "00000000-0000-4000-8000-000000000042"
        api_module.jobs[job_id] = {"job_id": job_id, "status": "queued"}
        request = api_module.SimulationRequest(
            symbols=["WORKFLOW"],
            weights=[1.0],
            method="historical_bootstrap",
            paths=100,
            horizon=5,
            seed=42,
        )
        api_module._run_simulation(job_id, request)
        result = api_module.jobs[job_id]
        assert result["status"] == "succeeded", str(result)
        assert result["result"]["risk"]["var"] is not None
        detail = api_module.experiment_detail(job_id)
        assert detail["data_observations"] == 59
        report = api_module.experiment_report(job_id)
        assert report.media_type == "application/pdf"
    finally:
        api_module.DATA_DIR = previous_dir
        api_module.datasets.clear()
        api_module.datasets.update(previous_data)
        api_module.manifests.clear()
        api_module.manifests.update(previous_manifests)
