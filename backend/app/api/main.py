from __future__ import annotations

import hashlib
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal
from uuid import uuid4

import numpy as np
import pandas as pd
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, model_validator

from app.core.config import settings
from app.core.logging import configure_logging, get_logger
from app.data.acquisition import import_csv
from app.data.preprocessing import aligned_returns
from app.data.validation import validate_ohlcv
from app.database.models import Experiment
from app.research.analytics import summarize_returns
from app.research.regime_detection import fit_regimes, regime_features
from app.research.volatility import fit_garch11
from app.risk.backtesting import rolling_historical_var
from app.risk.metrics import (
    expected_shortfall,
    parametric_var,
    risk_summary,
    value_at_risk,
    volatility_contributions,
)
from app.services.experiments import get_experiment, initialize, list_experiments, save_experiment
from app.simulation.engine import portfolio_paths, simulate
from app.simulation.regime_switching import regime_switching_simulation
from app.stress.historical_events import EVENTS, replay_event
from app.stress.hypothetical import apply_shocks


@asynccontextmanager
async def lifespan(_app):
    configure_logging()
    initialize()
    _load_saved_datasets()
    logger.info("BLACKSWAN API ready", extra={"status": "ready"})
    yield


app = FastAPI(
    title="BLACKSWAN Research API",
    version="0.1.0",
    lifespan=lifespan,
    description="Historical portfolio risk research. Results are conditional estimates, not forecasts.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:5173").split(","),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
logger = get_logger(__name__)
executor = ThreadPoolExecutor(max_workers=settings.simulation_workers)
lock = Lock()
datasets: dict[str, pd.DataFrame] = {}
manifests: dict[str, dict] = {}
jobs: dict[str, dict] = {}
DATA_DIR = settings.data_dir


def _store_dataset(symbol: str, exchange: str, frame: pd.DataFrame, manifest: dict):
    symbol = symbol.upper()
    public_manifest = {"symbol": symbol, "exchange": exchange.upper(), **manifest}
    for subdir in ("processed", "manifests"):
        (DATA_DIR / subdir).mkdir(parents=True, exist_ok=True)
    frame.to_csv(DATA_DIR / "processed" / f"{symbol}.csv", index=False)
    (DATA_DIR / "manifests" / f"{symbol}.json").write_text(
        json.dumps(public_manifest, indent=2, default=str), encoding="utf-8"
    )
    with lock:
        datasets[symbol] = frame
        manifests[symbol] = public_manifest


def _load_saved_datasets():
    manifest_dir = DATA_DIR / "manifests"
    processed_dir = DATA_DIR / "processed"
    if not manifest_dir.exists():
        return
    for manifest_path in manifest_dir.glob("*.json"):
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            data_path = processed_dir / f"{manifest['symbol']}.csv"
            frame = pd.read_csv(data_path, parse_dates=["date"])
            validation = validate_ohlcv(frame)
            if not validation.valid:
                logger.error(
                    "Cached market data failed revalidation", extra={"symbol": manifest["symbol"]}
                )
                continue
            with lock:
                datasets[manifest["symbol"]] = frame
                manifests[manifest["symbol"]] = manifest
        except (OSError, ValueError, KeyError, json.JSONDecodeError) as exc:
            # A damaged cache is left on disk and reported as unavailable for manual repair.
            logger.error(
                "Unable to load cached market data: %s", exc, extra={"symbol": manifest_path.stem}
            )
            continue


class ImportRequest(BaseModel):
    file_path: str
    source: str = Field(min_length=1, max_length=200)
    symbol: Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")]
    exchange: str = "NSE"


class SimulationRequest(BaseModel):
    symbols: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")]] = Field(
        min_length=1, max_length=20
    )
    weights: list[float]
    method: Literal["gaussian", "historical_bootstrap", "block_bootstrap", "regime_switching"] = (
        "historical_bootstrap"
    )
    paths: int = Field(default=2000, ge=100, le=100000)
    block_size: int = Field(default=5, ge=1, le=252)
    horizon: int = Field(default=21, ge=1, le=1000)
    initial_capital: float = Field(default=1_000_000, gt=0)
    confidence: float = Field(default=0.95, gt=0, lt=1)
    seed: int = 7
    loss_threshold: float | None = Field(default=None, gt=0)
    crisis_correlation: float | None = Field(default=None, gt=-1, lt=1)
    rebalancing: Literal["buy_and_hold", "daily"] = "buy_and_hold"

    @model_validator(mode="after")
    def weights_match(self):
        if len(self.weights) != len(self.symbols):
            raise ValueError("weights length must match symbols length")
        if (
            any(not np.isfinite(w) or w < 0 for w in self.weights)
            or abs(sum(self.weights) - 1) > 1e-8
        ):
            raise ValueError("Long-only weights must be nonnegative and sum to one")
        if self.crisis_correlation is not None and self.method != "regime_switching":
            raise ValueError("crisis_correlation sensitivity requires regime_switching methodology")
        if self.paths * self.horizon * len(self.symbols) > 2_000_000:
            raise ValueError("Simulation size exceeds the 2,000,000 path-step-asset limit")
        return self


class PortfolioRiskRequest(BaseModel):
    symbols: list[Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,31}$")]] = Field(
        min_length=1, max_length=20
    )
    weights: list[float]
    initial_capital: float = Field(gt=0)
    confidence: float = Field(default=0.95, gt=0, lt=1)
    horizon: int = Field(default=1, ge=1, le=252)
    rebalancing: Literal["buy_and_hold", "daily"] = "buy_and_hold"

    @model_validator(mode="after")
    def check_weights(self):
        if (
            len(self.symbols) != len(self.weights)
            or any(not np.isfinite(w) or w < 0 for w in self.weights)
            or abs(sum(self.weights) - 1) > 1e-8
        ):
            raise ValueError("Long-only weights must match symbols and sum to one")
        return self


def _run_simulation(job_id: str, request: SimulationRequest):
    logger.info("Simulation job started", extra={"job_id": job_id, "method": request.method})
    with lock:
        jobs[job_id]["status"] = "running"
        jobs[job_id]["started_at"] = datetime.now(UTC).isoformat()
    try:
        with lock:
            selected = {s: datasets[s].copy() for s in request.symbols if s in datasets}
        if len(selected) != len(request.symbols):
            raise ValueError("One or more symbols have not been imported")
        returns = aligned_returns(selected)
        if request.method == "regime_switching":
            portfolio_history = returns.to_numpy() @ request.weights
            features = regime_features(pd.Series(portfolio_history, index=returns.index))
            aligned = returns.loc[features.index]
            fitted = fit_regimes(features, seed=request.seed)
            states = fitted.model.predict(fitted.scaler.transform(features[fitted.feature_columns]))
            regime_result = regime_switching_simulation(
                aligned,
                states,
                fitted.model.transmat_,
                request.weights,
                paths=request.paths,
                horizon=request.horizon,
                initial_capital=request.initial_capital,
                seed=request.seed,
                crisis_corr=request.crisis_correlation,
                rebalancing=request.rebalancing,
            )
            result = {
                **regime_result,
                "method": request.method,
                "paths": request.paths,
                "horizon": request.horizon,
                "portfolio_returns": regime_result["portfolio_returns"],
                "portfolio_values": regime_result["portfolio_values"],
            }
        else:
            result = simulate(
                returns,
                request.weights,
                method=request.method,
                paths=request.paths,
                horizon=request.horizon,
                initial_capital=request.initial_capital,
                seed=request.seed,
                block_size=request.block_size,
                rebalancing=request.rebalancing,
            )
        summary = risk_summary(
            request.initial_capital,
            result["terminal_values"],
            request.confidence,
            values=result["portfolio_values"],
            loss_threshold=request.loss_threshold,
        )
        result_payload = {
            k: v.tolist() if hasattr(v, "tolist") else v
            for k, v in result.items()
            if k not in {"portfolio_returns", "portfolio_values", "terminal_values", "regime_paths"}
        }
        result_payload["risk"] = {k: v for k, v in summary.items() if k != "losses"}
        result_payload["terminal_values"] = result["terminal_values"].tolist()
        result_payload["sample_paths"] = result["portfolio_values"][
            : min(100, request.paths)
        ].tolist()
        result_payload["assets"] = request.symbols
        provenance = {s: manifests[s] for s in request.symbols}
        save_experiment(
            Experiment(
                id=job_id,
                assets=request.symbols,
                weights=request.weights,
                data_start=returns.index.min().date().isoformat(),
                data_end=returns.index.max().date().isoformat(),
                data_observations=len(returns),
                method=request.method,
                paths=request.paths,
                horizon=request.horizon,
                confidence=request.confidence,
                seed=request.seed,
                initial_capital=request.initial_capital,
                result=result_payload,
                provenance=provenance,
                model_configuration={
                    "block_size": request.block_size
                    if request.method == "block_bootstrap"
                    else None,
                    "crisis_correlation": request.crisis_correlation,
                    "rebalancing": request.rebalancing,
                    "transaction_costs": 0,
                    "annualization_sessions": 252,
                },
            )
        )
        with lock:
            jobs[job_id].update(
                status="succeeded",
                result=result_payload,
                experiment_id=job_id,
                completed_at=datetime.now(UTC).isoformat(),
            )
        logger.info(
            "Simulation job completed",
            extra={"job_id": job_id, "method": request.method, "status": "succeeded"},
        )
    except Exception as exc:
        logger.exception(
            "Simulation job failed", extra={"job_id": job_id, "method": request.method}
        )
        with lock:
            jobs[job_id].update(
                status="failed", error=str(exc), completed_at=datetime.now(UTC).isoformat()
            )


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "blackswan-api", "timestamp": datetime.now(UTC).isoformat()}


@app.get("/api/v1/market-data")
def list_market_data():
    return {"datasets": list(manifests.values())}


@app.post("/api/v1/market-data/import", status_code=201)
def import_market_data(request: ImportRequest):
    path = Path(request.file_path).expanduser().resolve()
    if not path.is_file():
        raise HTTPException(404, "CSV file does not exist on API host")
    try:
        frame, manifest = import_csv(
            path, source=request.source, symbol=request.symbol, exchange=request.exchange
        )
    except (ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc
    _store_dataset(request.symbol, request.exchange, frame, manifest)
    return manifests[request.symbol.upper()]


@app.post("/api/v1/market-data/upload", status_code=201)
async def upload_market_data(
    file: UploadFile = File(...),  # noqa: B008 - FastAPI injects the multipart upload
    source: str = Form(..., max_length=200),
    symbol: str = Form(...),
    exchange: str = Form("NSE"),
):
    if not file.filename or Path(file.filename).suffix.lower() != ".csv":
        raise HTTPException(422, "Upload a CSV file")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,31}", symbol):
        raise HTTPException(
            422, "Symbol must contain only letters, numbers, dots, underscores or hyphens"
        )
    raw_dir = DATA_DIR / "raw"
    raw_dir.mkdir(parents=True, exist_ok=True)
    content = await file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        raise HTTPException(413, "CSV upload exceeds the 100 MiB limit")
    safe_symbol = symbol.upper()
    digest_prefix = hashlib.sha256(content).hexdigest()[:12]
    target = raw_dir / f"{safe_symbol}_{digest_prefix}_{Path(file.filename).name}"
    target.write_bytes(content)
    try:
        frame, manifest = import_csv(target, source=source, symbol=symbol, exchange=exchange)
    except (ValueError, OSError) as exc:
        target.unlink(missing_ok=True)
        raise HTTPException(422, str(exc)) from exc
    _store_dataset(symbol, exchange, frame, manifest)
    return manifests[symbol.upper()]


@app.get("/api/v1/analytics/{symbol}")
def analytics(symbol: str):
    with lock:
        frame = datasets.get(symbol.upper())
    if frame is None:
        raise HTTPException(404, "Dataset is not imported")
    returns = aligned_returns({symbol.upper(): frame})
    return summarize_returns(returns)


@app.post("/api/v1/risk/portfolio")
def portfolio_risk(request: PortfolioRiskRequest):
    with lock:
        selected = {s: datasets[s].copy() for s in request.symbols if s in datasets}
    if len(selected) != len(request.symbols):
        raise HTTPException(404, "One or more datasets are not imported")
    returns = aligned_returns(selected)
    portfolio_array, _ = portfolio_paths(
        returns.to_numpy()[None, :, :],
        request.weights,
        request.initial_capital,
        request.rebalancing,
    )
    portfolio = portfolio_array[0]
    losses = -portfolio * request.initial_capital
    cov = returns.cov().to_numpy() * 252
    contributions = volatility_contributions(np.asarray(request.weights), cov)
    total_volatility = float(
        np.sqrt(np.asarray(request.weights) @ cov @ np.asarray(request.weights))
    )
    return {
        "observations": len(returns),
        "loss_convention": "positive values are losses; historical daily loss = -portfolio simple return × capital",
        "historical_var": value_at_risk(losses, request.confidence),
        "historical_expected_shortfall": expected_shortfall(losses, request.confidence),
        "parametric": parametric_var(
            portfolio, request.initial_capital, request.confidence, request.horizon
        ),
        "annualized_portfolio_volatility": total_volatility,
        "annualized_component_volatility": dict(
            zip(returns.columns, contributions.tolist(), strict=True)
        ),
        "component_contributions_reconcile": bool(
            np.isclose(contributions.sum(), total_volatility)
        ),
        "annualization_sessions": 252,
    }


class HypotheticalStressRequest(BaseModel):
    weights: list[float] = Field(min_length=1)
    shocks: list[float] = Field(min_length=1)
    initial_capital: float = Field(gt=0)


@app.get("/api/v1/stress/events")
def historical_events():
    return {
        "events": [
            {"event": name, "window_start": dates[0], "window_end": dates[1]}
            for name, dates in EVENTS.items()
        ],
        "note": "Event windows are research conventions. Outcomes require uploaded observations in the window.",
    }


@app.post("/api/v1/stress/hypothetical")
def hypothetical_stress(request: HypotheticalStressRequest):
    try:
        return apply_shocks(request.weights, request.shocks, request.initial_capital)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/stress/events/{event}")
def historical_stress(
    event: str,
    symbols: str,
    weights: str,
    rebalancing: Literal["buy_and_hold", "daily"] = "buy_and_hold",
):
    selected_symbols = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    try:
        numeric_weights = [float(w) for w in weights.split(",")]
    except ValueError as exc:
        raise HTTPException(422, "Weights must be comma-separated numbers") from exc
    with lock:
        selected = {s: datasets[s].copy() for s in selected_symbols if s in datasets}
    if len(selected) != len(selected_symbols):
        raise HTTPException(404, "One or more datasets are not imported")
    try:
        return replay_event(aligned_returns(selected), numeric_weights, event, rebalancing)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/validation/var/{symbol}")
def validate_var(
    symbol: str,
    window: int = Query(252, ge=20, le=2000),
    confidence: float = Query(0.95, gt=0, lt=1),
):
    with lock:
        frame = datasets.get(symbol.upper())
    if frame is None:
        raise HTTPException(404, "Dataset is not imported")
    returns = aligned_returns({symbol.upper(): frame})[symbol.upper()].to_numpy()
    try:
        return rolling_historical_var(returns, window=window, confidence=confidence)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/research/garch/{symbol}")
def garch_research(symbol: str, horizon: int = Query(21, ge=1, le=252)):
    with lock:
        frame = datasets.get(symbol.upper())
    if frame is None:
        raise HTTPException(404, "Dataset is not imported")
    returns = aligned_returns({symbol.upper(): frame})[symbol.upper()]
    try:
        return fit_garch11(returns, forecast_horizon=horizon).__dict__
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(422, str(exc)) from exc


@app.get("/api/v1/research/regimes/{symbol}")
def regime_research(symbol: str, window: int = Query(21, ge=2, le=252)):
    with lock:
        frame = datasets.get(symbol.upper())
    if frame is None:
        raise HTTPException(404, "Dataset is not imported")
    returns = aligned_returns({symbol.upper(): frame})[symbol.upper()]
    features = regime_features(returns, window=window)
    try:
        split = int(len(features) * 0.8)
        if split < 100 or len(features) <= split:
            raise ValueError(
                "Need enough regime feature observations for a chronological train/test split"
            )
        training = features.iloc[:split]
        testing = features.iloc[split:]
        fitted = fit_regimes(training)
        training_filtered = fitted.infer(training)
        initial_probabilities = (
            training_filtered.filter(like="probability_state_").iloc[-1].to_numpy()
        )
        inference = fitted.infer(testing, initial_probabilities=initial_probabilities)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return {
        "transition_matrix": fitted.transition,
        "state_to_regime": fitted.state_to_label,
        "regime_volatility": fitted.state_volatility,
        "warnings": fitted.warnings,
        "training_period": [
            training.index.min().date().isoformat(),
            training.index.max().date().isoformat(),
        ],
        "out_of_sample_period": [
            testing.index.min().date().isoformat(),
            testing.index.max().date().isoformat(),
        ],
        "out_of_sample_observations": len(testing),
        "timeline": [
            {
                "date": d.date().isoformat(),
                "regime": row.regime,
                "probabilities": [float(row[f"probability_state_{i}"]) for i in range(3)],
            }
            for d, row in inference.iterrows()
        ],
    }


@app.post("/api/v1/simulations", status_code=202)
def create_simulation(request: SimulationRequest):
    job_id = str(uuid4())
    with lock:
        jobs[job_id] = {
            "job_id": job_id,
            "status": "queued",
            "created_at": datetime.now(UTC).isoformat(),
        }
    executor.submit(_run_simulation, job_id, request)
    return jobs[job_id]


@app.get("/api/v1/simulations/{job_id}")
def get_simulation(job_id: str):
    with lock:
        job = jobs.get(job_id)
    if job is not None:
        return job
    experiment = get_experiment(job_id)
    if experiment is None:
        raise HTTPException(404, "Simulation job not found")
    return {
        "job_id": experiment.id,
        "status": "succeeded",
        "experiment_id": experiment.id,
        "created_at": experiment.created_at.isoformat(),
        "result": experiment.result,
    }


@app.get("/api/v1/experiments")
def experiments():
    return [
        {
            "experiment_id": e.id,
            "created_at": e.created_at.isoformat(),
            "assets": e.assets,
            "weights": e.weights,
            "method": e.method,
            "paths": e.paths,
            "horizon": e.horizon,
            "confidence": e.confidence,
            "initial_capital": e.initial_capital,
            "model_configuration": e.model_configuration,
            "data_start": e.data_start,
            "data_end": e.data_end,
            "risk": e.result.get("risk", {}),
        }
        for e in list_experiments()
    ]


@app.get("/api/v1/experiments/{experiment_id}")
def experiment_detail(experiment_id: str):
    e = get_experiment(experiment_id)
    if e is None:
        raise HTTPException(404, "Experiment not found")
    return {
        "experiment_id": e.id,
        "created_at": e.created_at.isoformat(),
        "assets": e.assets,
        "weights": e.weights,
        "method": e.method,
        "paths": e.paths,
        "horizon": e.horizon,
        "confidence": e.confidence,
        "seed": e.seed,
        "initial_capital": e.initial_capital,
        "model_version": e.model_version,
        "model_configuration": e.model_configuration,
        "data_period": [e.data_start, e.data_end],
        "data_observations": e.data_observations,
        "result": e.result,
        "provenance": e.provenance,
    }


@app.get("/api/v1/reports/{experiment_id}.pdf")
def experiment_report(experiment_id: str):
    e = get_experiment(experiment_id)
    if e is None:
        raise HTTPException(404, "Experiment not found")
    from io import BytesIO

    from reportlab.graphics import renderPDF
    from reportlab.graphics.charts.barcharts import VerticalBarChart
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4)
    _, height = A4
    y = height - 55
    lines = [
        "BLACKSWAN | Quantifying the Uncertain",
        "Quantitative portfolio risk research report",
        "",
        "Executive summary",
        f"Method: {e.method}; {e.paths:,} paths; {e.horizon} sessions; seed {e.seed}.",
        "Results are conditional model estimates and are not guaranteed forecasts.",
        "",
        "Portfolio configuration",
        f"Assets: {', '.join(e.assets)}",
        f"Weights: {e.weights}",
        f"Initial capital: INR {e.initial_capital:,.2f}",
        f"Confidence level: {e.confidence:.0%}",
        "",
        "Data provenance",
        f"Observation period: {e.data_start} to {e.data_end} ({e.data_observations} rows).",
        f"Provenance: {e.provenance}",
        "",
        "Risk results (loss = initial capital minus terminal value)",
    ]
    for key, value in e.result.get("risk", {}).items():
        lines.append(
            f"{key.replace('_', ' ').title()}: {value:,.4f}"
            if isinstance(value, (float, int))
            else f"{key}: {value}"
        )
    lines += [
        "",
        "Stress-test outcomes: not run in this experiment.",
        "Out-of-sample model validation: not run in this experiment.",
        "",
        "Methodology and assumptions",
        (
            f"Daily simple returns; {e.model_configuration.get('rebalancing', 'buy_and_hold')} "
            "rebalancing; no transaction costs; 252 sessions/year."
        ),
        "VaR is an empirical quantile of terminal capital loss. Expected shortfall is mean empirical tail loss.",
        f"Data provenance (source, digest, validation): {e.provenance}",
        f"Model version: {e.model_version}.",
        f"Model configuration: {e.model_configuration}.",
        "Limitations",
        "Historical sampling and model assumptions do not capture all future structural changes.",
        "No investment recommendation is made.",
    ]
    # The histogram uses actual simulated terminal values stored with this experiment.
    terminal = e.result.get("terminal_values", [])
    if terminal:
        counts, edges = __import__("numpy").histogram(terminal, bins=20)
        chart = VerticalBarChart()
        chart.x = 38
        chart.y = 25
        chart.width = 450
        chart.height = 145
        chart.data = [counts.tolist()]
        chart.categoryAxis.categoryNames = [
            f"{(edges[i] + edges[i + 1]) / 2 / 1e6:.1f}" for i in range(len(counts))
        ]
        chart.categoryAxis.labels.fontSize = 6
        chart.categoryAxis.labels.angle = 45
        chart.valueAxis.valueMin = 0
        chart.valueAxis.labels.fontSize = 7
        drawing = Drawing(500, 190)
        drawing.add(chart)
        renderPDF.draw(drawing, pdf, 48, height - 455)
        y = height - 480
    for line in lines:
        if y < 55:
            pdf.showPage()
            y = height - 55
        pdf.drawString(48, y, line[:110])
        y -= 18
    pdf.save()
    output.seek(0)
    return StreamingResponse(
        output,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename=blackswan-{experiment_id}.pdf"},
    )
