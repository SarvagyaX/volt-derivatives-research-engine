# VOLT Phase 3 Completion Report (`v1.0.0`)

## Executive Summary

VOLT has been upgraded from `v0.2.0` to release-ready `v1.0.0`, integrating Joint Power-Law SSVI surface calibration, Heston stochastic volatility pricing/calibration, multi-asset option-chain inspection, look-ahead-free rolling VaR/ES backtesting with Kupiec/Christoffersen statistical tests, cross-model runtime benchmarking, experiment reproduction/export, API security hardening, and a 17-section React terminal.

## Phase 3 Implementation Matrix

| Workstream | Backend Modules | API Endpoints | Frontend Modules | Verification |
| :--- | :--- | :--- | :--- | :--- |
| **Joint Power-Law SSVI** | `services/surfaces/ssvi.py`, `surface.py` | `/surfaces/build`, `/surfaces/ssvi-fit` | `IvSurfaceLabPage.tsx` | 2 unit/API tests + Chrome 3D SSVI QA |
| **Heston Stochastic Vol** | `services/heston/model.py`, `calibration.py` | `/heston/price`, `/heston/calibrate` | `HestonLabPage.tsx` | CF parity/BSM limit, MC vs CF, calibration recovery + UI |
| **Multi-Asset Option Chains** | `services/data/datasets.py` | `/datasets/option-chain/{id}/inspect` | `DatasetManagerPage.tsx` | Path sanitization, 413 cap, per-contract IV, UI inspection |
| **Rolling VaR Backtesting** | `services/risk/backtesting.py` | `/risk/backtest` | `VarEsLabPage.tsx` | No-look-ahead test, Kupiec/Christoffersen/Acerbi Z2 + UI |
| **Cross-Model Benchmark** | `services/benchmarks/compare.py` | `/benchmarks/compare` | `ModelBenchmarkLabPage.tsx` | 9-solver consistency tests + runtime bar chart |
| **Experiments & Hardening** | `main.py`, `phase3_routes.py`, `routes.py` | `/experiments/export`, `/experiments/{id}/reproduce` | `ExperimentsPage.tsx`, `MetricTile.tsx` | CSV/JSON export, 422 incomplete-param guard, security headers |

## Measured Local CPU Performance Profile

Measured in-process via `backend/.venv/Scripts/python.exe` (Windows CPU, single-process):

| Operation | Measured Mean / Wall Runtime |
| :--- | :---: |
| Black-Scholes-Merton (50-run average) | `0.01 ms` |
| Heston Characteristic Function (`quad`) | `2.05 ms` |
| Portfolio Risk Valuation (2 positions + stress prep) | `3.43 ms` |
| CRR Binomial American (`N=500` steps) | `23.15 ms` |
| Rolling VaR Backtest (120 out-of-sample days, 60d window) | `31.48 ms` |
| European Control-Variate Monte Carlo (`20k` paths, `50` steps) | `48.37 ms` |
| Heston Full-Truncation Euler MC (`25k` paths, `100` steps) | `72.01 ms` |
| Multi-Asset Option-Chain CSV Validation (`250` contracts) | `103.09 ms` |
| Longstaff-Schwartz American MC (`20k` paths, `50` steps) | `471.37 ms` |
| Heston Calibration (`10` cross-sectional quotes) | `564.33 ms` |
| Crank-Nicolson American PSOR PDE (`160 x 160` grid) | `800.26 ms` |
| Cross-Model 9-Solver Benchmark Suite | `821.05 ms` |
| Full IV Surface + Raw SVI + Constrained Joint SSVI | `3,460.41 ms` |

## Defects Found & Remediated During Phase 3 Audit & QA

1. **Experiment Reproduction `KeyError` on Partial Parameter Payloads**: Fixed in `phase3_routes.py` to support both nested `params` objects (from `/heston/price`) and flat parameter maps, and return HTTP `422` cleanly on missing keys instead of HTTP `500`.
2. **Option-Chain Dataset Leakage into `Volatility Lab` (HTTP `500`)**: Found during Chrome browser walkthrough when navigating to `Volatility Lab` with only an `option_chain` dataset stored in SQLite. Fixed in `VolatilityLabPage.tsx` (filtering out `option_chain` datasets) and guarded in `backend/app/api/routes.py` (`GET /datasets/{id}` and `POST /volatility/historical` now return HTTP `422` for non-historical dataset types).
3. **Filename Path Traversal & OS Character Sanitization**: Hardened `sanitize_filename` in `datasets.py` to normalize both `/` and `\` separators and replace Windows-forbidden characters `[<>:"|?*\x00-\x1f]`.
4. **Heston `price` Helper Code Quality & UI Polish**: Simplified Put-Call parity ternary expression (`ruff SIM108`), truncated long sublabels in `MetricTile.tsx`, added `whitespace-nowrap` to `ExperimentsPage` runtime column, and rendered all 9 solver labels on `ModelBenchmarkLabPage` X-axis.
5. **Docker Compose Environment Parsing (`SettingsError` on `VOLT_CORS_ORIGINS`)**: Pydantic Settings v2 attempted `json.loads()` on comma-separated `VOLT_CORS_ORIGINS` before invoking `field_validator(..., mode="before")`. Fixed by annotating `cors_origins: Annotated[list[str], NoDecode]` in `backend/app/core/config.py`, supporting both comma-separated and JSON array formats while strictly rejecting empty, non-HTTP, and wildcard (`*`) origins (verified in `tests/test_config.py`).
6. **Docker Port Collision, Nginx Proxy Limits & Swagger Routing**: Unrelated host service occupied port `8000`. Updated `docker-compose.yml` to bind `127.0.0.1:${VOLT_BACKEND_PORT:-8001}:8000` and `127.0.0.1:${VOLT_FRONTEND_PORT:-3000}:80`, added container healthchecks and `restart: unless-stopped`, added `.dockerignore` files, raised Nginx `client_max_body_size` to `12m`, proxied `/docs`, `/redoc`, `/openapi.json`, and `/api/` cleanly in `frontend/nginx.conf` and `vite.config.ts`, and removed hardcoded `127.0.0.1:8000` Swagger links from UI components.
