# VOLT — Testing & Verification Summary (`v1.0.0`)

## 1. Backend Verification (`ruff` & `pytest`)

Executed from `backend/`:
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest tests -v
```
- **`ruff check .`**: **All checks passed** (`0` errors).
- **`pytest tests -v`**: **67 passed, 0 failed** in `33.32s` across:
  - `tests/test_api.py` (Phase 1 REST API & SQLite persistence)
  - `tests/test_config.py` (Docker comma-separated `VOLT_CORS_ORIGINS`, JSON array format, default local origins, rejection of wildcard/empty/malformed CORS, invalid log level & empty DB URL)
  - `tests/test_pricing_models.py` (BSM Hull/erf benchmarks, parity, bounds, negative rates, high-step CRR stability, invalid CRR probability)
  - `tests/test_greeks_and_iv.py` (Analytical vs finite-difference Greeks, expiry/near-zero vol, IV recovery across $\sigma \in [0.02, 6.0]$, Brent fallback, arbitrage bound rejections)
  - `tests/test_strategies_and_volatility.py` (11 strategy presets, mixed multipliers, log-return HV, CSV validation rules, synthetic tagging)
  - `tests/test_surfaces_and_svi.py` (Raw SVI parameter recovery, Gatheral butterfly arbitrage detection, calendar arbitrage detection, extrapolation warnings, option-chain CSV mid/last & crossed bid/ask validation)
  - `tests/test_monte_carlo_lsmc_pde.py` (Seed reproducibility, measured variance reduction, resource caps, LSMC American put vs CRR & non-dividend call, Crank-Nicolson European/American convergence)
  - `tests/test_portfolio_var_experiments.py` (Portfolio valuation & multi-underlying safety, scenario shocks, Historical/Parametric/MC VaR & ES, backtest exceedances, Phase 2 API endpoints)
  - `tests/test_phase3_engines.py` (Joint SSVI recovery & constrained vs unconstrained arbitrage checks, Heston CF put-call parity & BSM limit & Feller violation, Heston Full-Truncation MC reproducibility & CF agreement, Heston calibration recovery, rolling VaR backtest strict look-ahead invariance & Kupiec/Christoffersen known sequences, cross-model 9-solver benchmark consistency, 413 oversized upload check, filename path-traversal sanitization, 422 guards on option-chain/incomplete reproduction, and CSV/JSON experiment export)

## 2. Frontend Verification (`tsc`, `eslint`, `vitest`, `vite build`)

Executed from `frontend/`:
```powershell
npm run typecheck
npm run lint
npm run test
npm run build
```
- **`tsc --noEmit`**: Passed (`0` errors).
- **`eslint src --max-warnings 0`**: Passed (`0` errors, `0` warnings).
- **`vitest run`**: **12 passed, 0 failed** across `3` test files (`App.test.tsx`, `Phase2.test.tsx`, `Phase3.test.tsx`) in `20.11s` with mocked `fetch`, Recharts `ResponsiveContainer`, and `plotly.js-gl3d-dist-min`.
- **`vite build`**: Succeeded in `19.81s`; initial entry JS `46.57 kB` (`15.06 kB` gzip), lazy route chunks `5.06–17.80 kB`, and `plotly-vendor` isolated (`1,762.40 kB`, `568.49 kB` gzip).

## 3. Docker Compose Build, Proxy & Persistence Verification

Executed against Docker Desktop (`29.6.1`, Docker Compose `v5.3.0`):
- **`docker compose config --quiet`**: Passed (`0`).
- **`docker compose up --build -d`**: Built `volt-backend` and `volt-frontend`, started both containers (`volt-backend` healthy on `127.0.0.1:8001->8000/tcp`, `volt-frontend` healthy on `127.0.0.1:3000->80/tcp`).
- **Nginx Reverse Proxy & Endpoints**: Verified HTTP `200 OK` on `http://127.0.0.1:8001/api/v1/health`, `http://127.0.0.1:3000/api/v1/health`, `http://127.0.0.1:3000/docs`, `http://127.0.0.1:3000/openapi.json`, and `http://127.0.0.1:3000/`.
- **Live CSV Ingestion & Persistence**:
  - Uploaded valid multi-asset `valid_multi_asset_chain.csv` (`20` contracts across `ALPHA`/`BETA`, SHA-256 `335d5c9157b6`) via `http://127.0.0.1:3000/api/v1/datasets/option-chain/upload`.
  - Uploaded malformed `bad_crossed_chain.csv` and verified clean HTTP `422` rejection (`Crossed bid/ask market (bid=5.5 > ask=4.9)`).
  - Created SQLite Experiment `#1` (`Docker Persistence Heston Check`), ran `docker compose restart`, then recreated containers via `docker compose down; docker compose up -d --wait`: verified datasets (`#1`, `#2`), filtered inspection (`10 / 20`, `10/10` valid IVs), and experiments remained intact inside the `volt_data` volume.

## 4. Live Browser Walkthrough Against Running Docker Stack (`http://127.0.0.1:3000`)

Verified in Chrome at `1440x900` and `768x900` directly against the live containerized Nginx/FastAPI stack:
- All **17 navigation pages** + Swagger `/docs` (`200 OK`) rendered and executed real user workflows with **0 JavaScript console errors** and **0 HTTP 4xx/5xx failures** across all 82 network requests.
- Confirmed `Volatility Lab` synthetic generation cleanly computes rolling volatility alongside existing `option_chain` datasets, `Dataset Manager` inspects uploaded multi-asset `valid_multi_asset_chain.csv` filtered to `ALPHA`, `IV Surface Lab` renders 3D `Joint SSVI`, `Heston SV Lab` calibrates cleanly, `VaR & ES Lab` runs Kupiec/Christoffersen/Acerbi backtests, `Benchmark Lab` displays all 9 solvers, and `Experiments` reproduces persisted Docker experiment `#1` -> `#2`.
- Tablet `768x900` check confirmed `scrollWidth: 762 === clientWidth: 762` (`hasOverflow: false`) and slide-over mobile drawer navigation.
- Updated screenshots in `docs/screenshots/` (`01_overview.png`, `09_iv_surface_lab.png`, `15_experiments_registry.png`, `17_dataset_manager.png`, `20_v1_tablet_responsive.png`) from live Docker sessions.
