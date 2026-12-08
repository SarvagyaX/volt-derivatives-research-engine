# VOLT `v1.0.0` Release Notes

**Release Version:** `v1.0.0`  
**Previous Version:** `v0.2.0`

## Highlights

- **Joint Power-Law SSVI Surface Engine**: Cross-maturity joint surface fitting separating in-calibration monotonicity/Theorem 4.2 soft penalties from post-calibration Gatheral $g(k)$ and calendar diagnostics, complete with 3D `Observed PCHIP` vs `Joint SSVI` toggle and residual plots.
- **Heston Stochastic Volatility Lab**: Branch-cut-safe Albrecher "Little Heston Trap" characteristic-function pricing, antithetic Full-Truncation Euler Monte Carlo cross-checking, Feller condition ratio telemetry, and nonlinear least-squares calibration.
- **Multi-Asset Option-Chain Inspector (`Dataset Manager`)**: Filtered inspection by underlying and observation date, per-contract implied volatility inversion, SHA-256 checksums, `mid` vs `last_price` selection, and upload size protection (`10 MB` backend cap, `12 MB` Nginx body ceiling).
- **Look-Ahead-Free Rolling VaR/ES Backtesting**: Strictly out-of-sample rolling backtest timeline with Kupiec POF ($\text{LR}_{\text{uc}}$), Christoffersen Markov Independence ($\text{LR}_{\text{ind}}$) & Conditional Coverage ($\text{LR}_{\text{cc}}$), and Acerbi-Szekely $Z_2$ Expected Shortfall tail severity diagnostics.
- **Cross-Model Benchmark Lab**: Unified 9-model comparison across constant-volatility and stochastic-volatility engines with measured CPU runtimes.
- **Experiment Reproducibility & Export**: Persistent `runtime_ms` tracking, `/api/v1/experiments/export` (`csv`/`json`), and one-click `/api/v1/experiments/{id}/reproduce`.
- **Containerization & Config Hardening**: Fixed `pydantic-settings` `NoDecode` parsing for comma-separated `VOLT_CORS_ORIGINS` (with strict validation rejecting empty/wildcard origins), defaulted Docker backend port mapping to `127.0.0.1:${VOLT_BACKEND_PORT:-8001}:8000` to prevent host `8000` conflicts, proxied `/api/`, `/docs`, `/redoc`, and `/openapi.json` through Nginx, added SQLite parent directory initialization, and verified full Docker build, healthchecks, and volume persistence across restarts and container recreation.

## Verification Summary

- Backend: `ruff check .` (`0` errors), `pytest tests -v` (**67 passed, 0 failed**).
- Frontend: `tsc --noEmit` (`0` errors), `eslint src --max-warnings 0` (`0` warnings), `vitest run` (**12 passed, 0 failed**), `vite build` (`19.81s`).
- Docker: `docker compose up --build -d` (`volt-backend` & `volt-frontend` both `healthy`), live CSV upload/rejection & SQLite persistence across `restart` + `down/up`, and 17-route Chrome browser QA at `1440x900` & `768x900` on `http://127.0.0.1:3000`.
