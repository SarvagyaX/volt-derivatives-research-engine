# VOLT `v1.0.0` Release Notes

**Release Version:** `v1.0.0`  
**Previous Version:** `v0.2.0`

## Highlights

- **Joint Power-Law SSVI Surface Engine**: Cross-maturity joint surface fitting separating in-calibration monotonicity/Theorem 4.2 constraints from post-calibration Gatheral $g(k)$ and calendar diagnostics, complete with 3D `Observed PCHIP` vs `Joint SSVI` toggle and residual plots.
- **Heston Stochastic Volatility Lab**: Branch-cut-safe Albrecher "Little Heston Trap" characteristic-function pricing, antithetic Full-Truncation Euler Monte Carlo cross-checking, Feller condition ratio telemetry, and nonlinear least-squares calibration.
- **Multi-Asset Option-Chain Inspector (`Dataset Manager`)**: Filtered inspection by underlying and observation date, per-contract implied volatility inversion, SHA-256 checksums, `mid` vs `last_price` selection, and upload size protection (`10 MB` cap).
- **Look-Ahead-Free Rolling VaR/ES Backtesting**: Strictly out-of-sample rolling backtest timeline with Kupiec POF ($\text{LR}_{\text{uc}}$), Christoffersen Markov Independence ($\text{LR}_{\text{ind}}$) & Conditional Coverage ($\text{LR}_{\text{cc}}$), and Acerbi-Szekely $Z_2$ Expected Shortfall tail severity diagnostics.
- **Cross-Model Benchmark Lab**: Unified 9-model comparison across constant-volatility and stochastic-volatility engines with measured CPU runtimes.
- **Experiment Reproducibility & Export**: Persistent `runtime_ms` tracking, `/api/v1/experiments/export` (`csv`/`json`), and one-click `/api/v1/experiments/{id}/reproduce`.
- **Release Hardening**: Tightened CORS methods, `X-Content-Type-Options` / `X-Frame-Options` / `Referrer-Policy` security headers, `413` upload size enforcement, path-traversal filename sanitization, `422` guards on mismatched dataset types, and Docker healthcheck dependency ordering (`condition: service_healthy`).

## Upgrade / Verification Notes

- Verified locally via `ruff check .` (0 errors), `pytest tests -v` (**57 passed**), `tsc --noEmit`, `eslint src --max-warnings 0`, `vitest run` (**12 passed**), `vite build`, `docker compose config --quiet`, and Chrome browser QA across all 17 views (`1440x900` & `768x900`).
- Live Docker container build (`docker compose up --build`) could not run in this environment because the Docker Desktop daemon pipe was inactive.
