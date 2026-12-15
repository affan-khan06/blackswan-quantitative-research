# BLACKSWAN — Quantifying the Uncertain

Research platform for portfolio risk using historical Indian market observations, reproducible stochastic simulation, volatility models and out-of-sample validation.

**Repository description:** Regime-aware Monte Carlo portfolio risk intelligence using historical Indian market data, stochastic simulation, GARCH volatility modelling and quantitative stress testing.

> Research software only. Simulations describe conditional distributions under stated assumptions; they are not guaranteed forecasts or investment advice.

## Status

The research specification and a working MVP are implemented. Current features include licensed CSV ingestion with persistent local raw/processed data, historical analytics, Gaussian/bootstrap/block/regime-switching simulation, GARCH/HMM diagnostics, VaR/ES, historical and hypothetical stress paths, walk-forward historical VaR testing, experiment persistence, PDF export, and a backend-driven research terminal. No market dataset or performance result is bundled until its provenance and redistribution rights are verified.

## Product boundaries

BLACKSWAN is designed for end-of-day portfolio risk research. It does not execute trades, provide investment recommendations, or promise predictive accuracy. Every displayed financial statistic must be computed from a provenance-tracked dataset or a clearly identified user-supplied dataset. Empty states are preferable to fabricated values.

## Architecture

See [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) for component and dependency maps, data contracts, model equations, leakage controls, integration boundaries, and technical uncertainties. The initial target structure is:

```text
backend/app/{api,core,data,research,simulation,risk,stress,database,schemas,services}/
backend/tests/
frontend/src/{api,components,pages,types}/
docs/
data/{raw,processed,manifests}/   # local only; excluded from Git
```

## Data acquisition

The supported first path is an explicit local CSV import of daily observations; the user must supply a file they are entitled to use. The acquisition adapter will later support Yahoo Finance as an opt-in research convenience only, subject to its current terms and provider restrictions. NSE downloads are not scraped: NSE's terms prohibit systematic automated collection, and its data policy restricts use and redistribution. For production or redistribution, obtain a written license from NSE/NSE Data or another authorized vendor. Details and source links are in [`docs/DATA_PROVENANCE.md`](docs/DATA_PROVENANCE.md).

## Local development

Run with `docker compose up --build` (Python 3.12, Node 22 and Docker required), or follow the direct developer commands in [`docs/DEVELOPMENT.md`](docs/DEVELOPMENT.md). The API and React/Vite client use PostgreSQL for experiments and ignored local files for uploaded datasets.

The separate lung imaging research project is in [`lung-detector/`](lung-detector/README.md); use its own Docker Compose file from that directory. It does not share the financial API, database, or datasets.

## Limitations

Risk estimates depend on sampling windows, instrument coverage, corporate-action treatment, model assumptions and portfolio conventions. Historical crises do not represent all possible future conditions. Simulated dependence can fail precisely when diversification is most needed. Several specified workflows remain incomplete; they are listed in the development guide. See the methodology documentation before interpreting results.
