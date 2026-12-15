# Development milestones

Milestones are delivered incrementally and documented at each boundary. Current implementation status:

1. **Research specification and architecture — complete.** Scope, data contract, equations, leakage policy, architecture and data licensing risks are documented.
2. **Dataset acquisition and quality — MVP complete.** Licensed CSV import, schema validation, raw/processed separation, manifest and persistent local cache. Exchange-calendar gap percentages need an authorized calendar.
3. **Historical analytics — MVP complete.** Returns, annualized statistics, rolling volatility, dependence and drawdown analytics.
4. **Monte Carlo — complete for core methods.** Gaussian, row bootstrap, block bootstrap and regime switching; seeded paths, explicit covariance diagnostics and portfolio convention.
5. **GARCH and regimes — MVP complete.** GARCH(1,1) fit/forecast diagnostics, Gaussian HMM state labeling, chronological out-of-sample regime inference, and regime-conditioned simulation. Extended regime diagnostics remain.
6. **Risk and stress — MVP complete.** Historical, Gaussian parametric and simulation VaR/ES, volatility contributions, event replay and per-asset hypothetical shocks. Richer volatility/correlation shock suites remain.
7. **Backtesting — partially complete.** Rolling historical VaR, exception counts, Kupiec POF and Christoffersen independence. Method-by-method rolling comparisons and Christoffersen conditional coverage combination remain.
8. **FastAPI — MVP complete.** Typed request validation, background simulation jobs, dataset/report/risk endpoints and SQLAlchemy experiment persistence. Failed/queued jobs are memory-backed; completed records survive restarts.
9. **React terminal — MVP complete.** All requested page areas are represented and driven by API results or honest empty/error states. Some pages expose only a first research workflow.
10. **Integration and deployment — partially complete.** Docker Compose, PostgreSQL, local file persistence, API workflow integration tests and production frontend build. Container execution was unavailable in this environment.
11. **Research documentation and release readiness — partial.** Architecture, equations, provenance, limitations and setup are documented. No screenshots or market findings are included because no redistributable market dataset is bundled.

## Quality gate for each milestone

List delivered files, run requested relevant tests, state results honestly, identify gaps, update documentation. No sample financial metrics will be invented to make a page look complete. Architecture decisions are recorded in `ARCHITECTURE.md`; the design intentionally separates market-data adapters from model code so new authorized sources do not rewrite the engine.

## Run locally

Requirements: Python 3.12, Node 22.12 or newer, and Docker Desktop with Compose. From the repository root:

```powershell
Copy-Item .env.example .env
docker compose up --build
```

Open `http://localhost:5173`; the API docs are at `http://localhost:8000/docs`. Compose starts PostgreSQL, FastAPI and Vite, and persists only local data under ignored `data/` and `postgres_data` paths. The checked-in fallback backend URL uses SQLite for direct local development. The API image installs hash-checked runtime dependencies from `backend/requirements.txt`; `backend/uv.lock` is the canonical uv lockfile.

For direct backend work:

```powershell
cd backend
uv sync --extra dev
uv run uvicorn app.main:app --reload
uv run pytest -q
uv run ruff check app tests
```

For frontend work:

```powershell
cd frontend
npm ci
npm run dev
npm run build
```

The clean npm install and audit currently report zero vulnerabilities across the frontend dependency tree. Re-run `npm audit` before release because advisories and dependency fixes change over time. The development server binds to loopback by default; Compose exposes it only on `127.0.0.1`.

Use the Command Center's CSV import form with a licensed daily OHLCV CSV. Required columns are Date, Open, High, Low and Close; Adj Close and Volume are optional. The source/provenance text is mandatory. Supported date and price aliases are normalized by the API. The import UI accepts a single instrument file at a time. Do not upload data you are not entitled to store or analyze.

## API surface

All endpoints use `/api/v1`; FastAPI generates the detailed schema at `/docs`.

| Endpoint | Purpose |
|---|---|
| `GET /health` | Readiness |
| `GET /market-data`, `POST /market-data/upload` | Dataset catalog and validated CSV import |
| `GET /analytics/{symbol}` | Descriptive statistics |
| `POST /risk/portfolio` | Historical and parametric VaR/ES plus reconciled volatility attribution |
| `GET /research/garch/{symbol}` | GARCH conditional volatility and forecast |
| `GET /research/regimes/{symbol}` | HMM transition matrix and filtered regime timeline |
| `POST /simulations`, `GET /simulations/{job_id}` | Background risk experiment and status/result |
| `GET /experiments`, `GET /experiments/{id}` | Persisted experiment archive and result |
| `GET /reports/{id}.pdf` | Experiment PDF with computed terminal distribution chart |
| `GET /validation/var/{symbol}` | Chronological historical VaR backtest |
| `GET /stress/events`, `GET /stress/events/{event}` | Event windows and observed replay |
| `POST /stress/hypothetical` | User-specified per-asset simple-return shocks |

## Data directory and cache

`data/raw/` stores uploaded source bytes, `data/processed/` holds validated normalized CSVs, and `data/manifests/` records source digest, coverage and validation details. A missing-session percentage is `null` until an authoritative exchange calendar is supplied; weekday assumptions are not presented as NSE holidays. On API startup, processed data and manifests are reloaded. The SQL database stores experiment records, not source market data.

## Remaining implementation work

This repository is a working research MVP, not yet a production release. Remaining work includes licensed/provider-specific data adapters, exchange-calendar-backed missing-session percentages, regime duration and conditional-distribution diagnostics, all-method rolling model comparison, Christoffersen conditional coverage combination, transaction-cost modeling, authentication/rate limits, persistent job records beyond completed experiments, richer stress correlation/volatility scenarios, broader report sections and release deployment controls. Unsupported values are not fabricated; pages show empty/error states until their endpoints return real results.
