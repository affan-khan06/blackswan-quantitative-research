# Data provenance and acquisition policy

## Default acquisition path

Import local daily OHLCV CSV files supplied by the researcher. Require explicit symbol, exchange, date, field mapping and source/license attestation. Preserve the input file in a local raw-data directory, compute a digest, and create a manifest. The application reports the coverage actually observed; it does not assume a target history length. It never downloads or commits a sample dataset by default.

## Source review

| Source | Intended role | Constraint / decision |
|---|---|---|
| NSE/NSE Data | Authoritative exchange historical prices, indices and India VIX | Do not scrape. NSE terms prohibit systematic automated collection. Data policy says usage is governed by agreements and restricts redistribution. Production use requires authorized access and a license that permits the use case. |
| Yahoo Finance via yfinance | Optional convenience adapter for personal/research experimentation | yfinance is third-party software and access method, not a data license. Verify current Yahoo terms and permissions; do not promise coverage, SLA, commercial use or redistribution. Do not package downloaded data. |
| Kaggle datasets | Candidate manually imported research data | Inspect dataset owner, provenance, license, coverage, adjustment methodology and redistribution rights before use. Dataset presence on Kaggle is not proof of rights or correctness. |
| Kenneth French Data Library | Optional factor research | Follow dataset-specific terms and attribution; not a replacement for Indian instrument OHLCV. |

## Acquisition and quality protocol

1. Preserve source bytes; record SHA-256, filename, source, retrieval/import timestamp, and license attestation.
2. Normalize dates to exchange session dates and validate uniqueness per `(symbol, exchange, session_date)`.
3. Verify positive OHLC/adjusted prices, OHLC ordering and nonnegative volume. Do not coerce invalid data without a recorded exclusion.
4. Compare gaps with an exchange calendar. Calendar closures are not missing observations. Expected-session gaps are reported.
5. Keep raw OHLCV and normalized/clean tables separately. Do not forward-fill prices or returns. Do not silently interpolate.
6. For portfolio panels, calculate each instrument's returns from its own consecutive observations, then select common dates. Report removed dates and coverage impact.
7. Preserve adjustment metadata and use adjusted close only where provider semantics and corporate actions are understood.
8. Emit a dataset manifest including observed start/end, count, missing-session share, source, instrument, validation status and limitations.

## Links reviewed 2026-11-18

- [NSE terms of use](https://www.nseindia.in/static/nse-terms-of-use) prohibit systematic or automated data collection from the site.
- [NSE Data Sharing & Usage Policy](https://www.nseindia.in/static/market-data/nse-data-policy) describes subscriber agreements and market-data usage/redistribution restrictions.
- [NSE historical reports](https://www.nseindia.in/static/resources/historical-reports-capital-market-daily-monthly-archives) provides exchange report listings; access does not itself grant redistribution rights.
- [yfinance project](https://github.com/ranaroussi/yfinance) is an unofficial open-source interface; software licensing does not grant rights to Yahoo's underlying data.
- Yahoo's [Terms of Service](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html) and the source's specific data-provider terms must be reviewed before deployment.

This is an engineering provenance policy, not legal advice. For a public or commercial service, obtain written authorization for access, storage, derived analytics and display/redistribution.
