# VOLT — REST API Reference (`/api/v1`, v1.0.0)

Interactive OpenAPI/Swagger documentation is served at `http://127.0.0.1:8000/docs` and ReDoc at `http://127.0.0.1:8000/redoc`.

## System & Core Pricing (Phase 1)
- `GET /api/v1/health` — Service health & version (`1.0.0`).
- `GET /api/v1/overview` — Engine status, supported modules, synthetic reference scenarios, recent calculations.
- `GET /api/v1/calculations/recent` — Recent calculation log from SQLite.
- `POST /api/v1/pricing/black-scholes` — Dividend-adjusted BSM European valuation.
- `POST /api/v1/pricing/binomial` — CRR binomial valuation (European & American).
- `POST /api/v1/pricing/compare` — BSM vs CRR convergence comparison.
- `POST /api/v1/greeks/calculate` — Analytical Greeks, central finite-difference check, and sensitivity curves.
- `POST /api/v1/implied-volatility/solve` — Safeguarded Newton-Raphson + Brent IV solver.
- `GET /api/v1/strategies/presets` & `POST /api/v1/strategies/payoff` — 11 strategy presets & multi-leg payoff/P&L analysis.

## Datasets, Option-Chain Ingestion & Historical Volatility
- `POST /api/v1/datasets/upload` — Strict historical price CSV upload (`10 MB` cap -> `413`, sanitized filename, SHA-256 checksum).
- `POST /api/v1/datasets/synthetic` — Synthetic GBM historical price demo generator.
- `POST /api/v1/datasets/option-chain/upload` — Multi-asset, multi-date option-chain CSV upload (`mid` vs `last_price`, crossed bid/ask & duplicate contract checks, `413` on oversized uploads).
- `POST /api/v1/datasets/option-chain/synthetic` — Synthetic option-chain generator (`multi_asset=true` generates `SYNTH_EQ_A` & `SYNTH_EQ_B`).
- `GET /api/v1/datasets` & `GET /api/v1/datasets/{dataset_id}` — List and retrieve `historical_prices` datasets (`422` if called on `option_chain`).
- `GET /api/v1/datasets/option-chain/{dataset_id}/inspect` — Filter contracts by `underlying` & `observation_date` and extract per-contract implied volatilities (`extract_iv=true`).
- `POST /api/v1/volatility/historical` — Log-return and rolling realized volatility analytics (`422` if passed an `option_chain` ID).

## Volatility Surfaces, Heston SV, Numerical Solvers & Risk
- `POST /api/v1/surfaces/build` — Extract IV surface (supports `underlying` & `observation_date` filtering), interpolate 3D grid, fit Raw SVI slices & Joint Power-Law SSVI, and run arbitrage diagnostics.
- `POST /api/v1/surfaces/svi-fit` & `POST /api/v1/surfaces/ssvi-fit` — Calibrate single-slice Raw SVI or multi-slice Joint Power-Law SSVI.
- `POST /api/v1/surfaces/evaluate` & `POST /api/v1/surfaces/arbitrage` — Point interpolation with extrapolation flags and static arbitrage verification.
- `POST /api/v1/heston/price` — Heston pricing via Albrecher Characteristic Function & Antithetic Full-Truncation Euler MC with Feller condition diagnostics.
- `POST /api/v1/heston/calibrate` — Bounded Heston parameter calibration to synthetic quotes or option-chain dataset slice.
- `POST /api/v1/monte-carlo/price` — European GBM Monte Carlo (Standard, Antithetic, Control Variate).
- `POST /api/v1/american/longstaff-schwartz` — American option pricing via Longstaff-Schwartz regression.
- `POST /api/v1/pde/crank-nicolson` — Rannacher-smoothed Crank-Nicolson PDE (+ PSOR American).
- `POST /api/v1/benchmarks/compare` — Cross-model 9-solver benchmark suite comparing prices, numerical errors, and measured CPU runtimes.
- `POST /api/v1/portfolio/analyze` — Multi-position portfolio valuation, aggregated Greeks, scenario shocks, and 2D stress matrix.
- `POST /api/v1/risk/var-es` — Historical, Parametric, and Monte Carlo VaR & Expected Shortfall.
- `POST /api/v1/risk/backtest` — Strictly look-ahead-free rolling 1D VaR & ES backtest with Kupiec POF, Christoffersen Independence/Conditional Coverage, and Acerbi-Szekely $Z_2$ ES diagnostics.
- `POST /api/v1/experiments`, `GET /api/v1/experiments`, `GET /api/v1/experiments/{id}`, `POST /api/v1/experiments/compare`, `GET /api/v1/experiments/export?format=csv|json`, `POST /api/v1/experiments/{id}/reproduce` — Immutable research experiment registry, export, and deterministic reproduction.
