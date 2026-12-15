# BLACKSWAN research specification and architecture

## Product scope

An end-of-day portfolio risk research system for Indian-listed instruments. The system manages a flow from licensed/user-provided observations through validated returns, models, simulations, risk measures, chronological evaluation, experiment records and a React research terminal. The UI is a client of the API: it never derives financial values from hard-coded examples.

## System architecture

```mermaid
flowchart LR
  SRC[Licensed vendor / user CSV] --> ACQ[Acquisition adapters]
  ACQ --> RAW[(Immutable raw cache + provenance)]
  RAW --> VAL[Validation and calendar alignment]
  VAL --> CLEAN[(Processed returns + manifest)]
  CLEAN --> RESEARCH[Analytics / covariance / GARCH / HMM]
  CLEAN --> SIM[Gaussian / bootstrap / block / regime simulation]
  RESEARCH --> SIM
  SIM --> RISK[VaR / ES / drawdown / attribution / backtest]
  RISK --> SVC[Typed application services]
  SVC --> API[FastAPI REST + job lifecycle]
  API --> WEB[React + TypeScript + Plotly]
  SVC --> DB[(PostgreSQL: experiments, jobs, metadata)]
  SVC --> PDF[PDF research report]
```

## Complete dependency map

| Layer | Depends on | Responsibility |
|---|---|---|
| `data/acquisition` | HTTP/file adapters, config | Retrieve/import without altering source; record source and retrieval time |
| `data/validation` | schemas, market calendar | Validate OHLCV, duplicates, gaps and dates; issue quality report |
| `data/preprocessing` | pandas, validation | Corporate-action-aware price choice, common-date alignment, returns |
| `research/analytics` | NumPy, pandas, SciPy | Descriptive statistics, drawdowns, rolling estimates |
| `research/covariance` | NumPy, SciPy | Covariance estimation, conditioning diagnostics and explicit stabilization |
| `research/volatility` | `arch` | GARCH(1,1) fit, diagnostics and conditional variance forecast |
| `research/regime_detection` | `hmmlearn`, scikit-learn | Gaussian HMM fit, volatility-based state labels, chronological inference |
| `simulation/*` | research outputs, NumPy | Independent path generation methods, seed and assumptions |
| `risk/*` | simulation/observed returns | Historical/parametric/Monte Carlo VaR, ES, attribution, backtests |
| `stress/*` | aligned observations, risk | Historical replay and explicitly hypothetical shock scenarios |
| `schemas` | Pydantic | Shared request/response and persistence contracts |
| `services` | data, research, simulation, risk, database | Workflow orchestration; no HTTP concerns |
| `api` | services, schemas | Validation, REST, job status/results, OpenAPI |
| `database` | SQLAlchemy, PostgreSQL | Durable experiment/job metadata; never raw market-data redistribution |
| `frontend` | API contracts | Inputs, result rendering, Plotly views and report downloads |

Primary Python dependencies: FastAPI, Pydantic, SQLAlchemy, PostgreSQL driver, NumPy, pandas, SciPy, scikit-learn, `arch`, `hmmlearn`, Pytest. Frontend: React, TypeScript, Vite, Tailwind CSS, Plotly.js. Deployment: Docker Compose, PostgreSQL, API and static frontend. Exact versions are pinned/locked during implementation and recorded in dependency files.

## Data contract

Each raw observation is keyed by `(asset_id, exchange, session_date)` and carries `open`, `high`, `low`, `close`, `adjusted_close` (nullable), `volume` (nullable), `source`, `retrieved_at`, and source-file/record identity. Prices are positive; OHLC ordering is checked; volume is nonnegative when present. Duplicates are errors until explicitly resolved. Missing sessions are compared with an exchange calendar and reported, never silently filled. Corporate-action-adjusted close is preferred for return analysis only when source semantics are documented. Raw source files remain immutable and separate from cleaned tables.

Dataset manifest: symbol, exchange, requested and observed coverage, observation count, source, retrieval timestamp, missing-session percentage, adjustment field, validation status and validation report reference. Cross-asset simulation uses an explicit common-session panel; no forward-fill of returns. Any removed rows and their reason are recorded.

## Mathematical methodology

Let adjusted price be `P[t]`. Simple return is `r[t]=P[t]/P[t-1]-1`; log return is `g[t]=ln(P[t]/P[t-1])`. Arithmetic-return portfolio aggregation is `r_p[t]=wᵀr[t]` for fixed daily weights. Wealth compounds as `V[t]=V[t-1](1+r_p[t])`; invalid returns `<= -1` are rejected. Rebalancing convention is explicit in each experiment.

Annualization uses `A=252` assumed trading sessions/year: annualized arithmetic mean `A*mean(r)`, annualized volatility `sqrt(A)*sd(r)` (sample standard deviation), Sharpe `sqrt(A)*mean(r-excess cash rate)/sd(r-excess cash rate)`, Sortino with downside deviation against declared minimum acceptable return. Rolling estimates state their window. Drawdown is `V[t]/max_{s<=t}V[s]-1`; maximum drawdown is its minimum. Skew and excess kurtosis are sample estimates and disclose convention.

Portfolio aggregation supports two explicit conventions. Under daily target-weight rebalancing, `r_p[t]=wᵀr[t]` and wealth compounds the daily portfolio return. Under buy-and-hold, initial capital is split by `w` into fixed units; `V[t]=V0 * Σ_i w_i Π_{u≤t}(1+r[i,u])`, and portfolio return is the ratio `V[t]/V[t-1]-1`. Buy-and-hold is the default. Transaction costs are currently zero and recorded as such.

For vector returns `x[t]`, sample covariance is `S`, correlation is `D⁻¹SD⁻¹`. Gaussian shocks use `Σ=LLᵀ`, `z~N(0,I)`, `x=μ+Lz`; Cholesky failure is surfaced. If explicitly enabled, shrinkage/diagonal jitter records pre/post eigenvalues and adjustment size; no silent repair. Historical bootstrap samples entire return rows to preserve cross-sectional dependence. Moving-block bootstrap samples contiguous blocks and truncates to horizon.

GARCH(1,1): `h[t]=ω+αε²[t-1]+βh[t-1]`, with `ω>0`, `α,β>=0`; covariance stationarity requires `α+β<1`. Fit/convergence and residual diagnostics are reported. GARCH models conditional variance, not return direction.

Gaussian HMM has latent states `s[t]`, transition probabilities `A[i,j]`, and state-conditional Gaussian emissions. State identities are assigned after fit by ascending estimated conditional volatility; unstable/tiny states are flagged. Any feature scaling, HMM fit and state mapping use training observations only. Out-of-sample filtering is sequential; test observations do not refit or relabel the model.

Regime simulation samples next state from the learned transition row and asset return vectors from training-only state-conditioned empirical distributions. Crisis sensitivity changes the correlation structure as an explicitly hypothetical stress; baseline and stressed assumptions/results are compared. A fixed crisis multiplier is a sensitivity experiment, not a forecast.

Loss is positive when harmful: `L=V0-Vh`. VaR at confidence `q` is empirical/parametric quantile of `L`; ES/CVaR is mean loss in the `q` tail with finite-sample convention documented. Historical VaR uses trailing observed portfolio returns; parametric VaR assumes a specified distribution; Monte Carlo VaR uses simulated outcomes. Component volatility contribution under weights `w` and covariance `Σ` is `RC_i=w_i(Σw)_i/sqrt(wᵀΣw)`, summing to portfolio volatility for positive volatility. These are volatility contributions, not expected-loss contributions.

Kupiec unconditional coverage tests exception count against `1-q`; Christoffersen tests first-order exception independence where sample size permits. Rolling forecasts are estimated only from prior observations, followed by next-session exceptions. Every model comparison uses the same dates and risk convention, reports counts and test power limitations, and never labels a failure as calibrated.

## Leakage and bias controls

Chronological date splits only. At forecast origin `t`, every fitted transform, mean/covariance, GARCH/HMM parameter, regime label and bootstrap pool is computed from data available through `t` only. Rolling VaR estimates use trailing or expanding training windows, then score the next unseen session. No random shuffle, centered rolling window, future-filled gaps or use of final-sample corporate constituents to imply historical investability. Historical index level analysis is distinguished from constituent backtests because the index embeds survivorship/reconstitution effects. Asset eligibility/history is point-in-time only where a defensible constituent history is available; otherwise explicitly out of scope.

## API and frontend integration

REST contracts are Pydantic models versioned under `/api/v1`. Short metadata/read endpoints can be synchronous. CPU-heavy tasks use a job lifecycle (`queued/running/succeeded/failed`, timestamps, errors, progress when measurable) and are executed outside async request handlers. An initial local deployment may use a bounded process/thread worker; persistence-backed queue integration is added if needed for deployment. Frontend submits typed payloads, polls actual job status, and renders charts only from returned observations/results. Empty states explain missing data or experiments. Plotly charts expose units, axes, legend and provenance.

## Risks and technical uncertainties

1. NSE data access/redistribution restrictions require a paid/authorized license for production or redistribution. Avoid scraping.
2. Yahoo Finance access through `yfinance` is an unofficial convenience and not cleared for commercial redistribution; do not ship cached Yahoo observations or depend on it for an SLA.
3. Historical adjusted-price semantics and index coverage vary by instrument/provider. Validate each field and retain source metadata.
4. Survivorship-free Indian equity universes and historical constituents may require licensed point-in-time security master data.
5. GARCH/HMM fits are sample-sensitive; state identification can be weak and is not a causal regime label.
6. Correlation breaks, tails and structural changes limit all stationary models.
7. PostgreSQL/background worker operation needs deployment secrets and operational monitoring before production use.
8. NSE calendar package coverage/version and holidays need independent verification against the licensed source's exchange calendar.

## Licensing review (2026-11-18)

NSE's current terms prohibit systematic automated collection from its website; its data policy describes market-data agreements and restricts redistribution. NSE historical files are not presumed open-licensed merely because publicly downloadable. Yahoo/yfinance access is not treated as a production or redistribution license. Therefore the first supported acquisition path is a local CSV supplied by the user under their own rights, with a provider adapter added only after terms are reviewed. See the links in `DATA_PROVENANCE.md`. Obtain legal review for a commercial deployment.
