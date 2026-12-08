# VOLT — Testing & Verification Summary (`v1.0.0`)

## 1. Backend Verification (`ruff` & `pytest`)

Executed from `backend/`:
```powershell
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest tests -v
```
- **`ruff check .`**: **All checks passed** (`0` errors).
- **`pytest tests -v`**: **57 passed, 0 failed** in `20.03s` across:
  - `tests/test_pricing_models.py` (BSM Hull/erf benchmarks, parity, bounds, negative rates, high-step CRR stability, invalid CRR probability)
  - `tests/test_greeks_and_iv.py` (Analytical vs finite-difference Greeks, expiry/near-zero vol, IV recovery across $\sigma \in [0.02, 6.0]$, Brent fallback, arbitrage bound rejections)
  - `tests/test_strategies_and_volatility.py` (11 strategy presets, mixed multipliers, log-return HV, CSV validation rules, synthetic tagging)
  - `tests/test_api.py` (Phase 1 REST API & SQLite persistence)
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
- **`vitest run`**: **12 passed, 0 failed** across `3` test files (`App.test.tsx`, `Phase2.test.tsx`, `Phase3.test.tsx`) in `16.38s` with mocked `fetch`, Recharts `ResponsiveContainer`, and `plotly.js-gl3d-dist-min`.
- **`vite build`**: Succeeded in `17.70s`; initial entry JS `46.56 kB` (`15.05 kB` gzip), lazy route chunks `5.06–17.80 kB`, and `plotly-vendor` isolated (`1,762.40 kB`, `568.49 kB` gzip).

## 3. Live Browser Walkthrough (`1440x900` & `768x900`)

Verified in Chrome against `uvicorn` (`127.0.0.1:8000`) and `vite` (`127.0.0.1:5173`):
- All **17 navigation pages** rendered cleanly with **0 JavaScript console errors** and **0 HTTP 500 responses** (an initial `Volatility Lab` HTTP 500 when an `option_chain` existed without `historical_prices` was caught during QA, fixed on both backend and frontend, and re-verified).
- Verified Joint Power-Law SSVI 3D toggle + residuals, Heston CF/MC & calibration + experiment save, Multi-Asset Dataset Manager demo generation/filtering/SQLite reload persistence, Rolling VaR Backtest (Kupiec + Christoffersen + Acerbi $Z_2$), 9-solver Cross-Model Benchmark, Experiment `Reproduce` action, and `768x900` mobile drawer layout.
- Updated and captured 20 screenshots in `docs/screenshots/` (`01_overview.png` through `20_v1_tablet_responsive.png`).
