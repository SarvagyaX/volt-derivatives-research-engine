# VOLT — Known Limitations & Scope Boundaries (`v1.0.0`)

## Mathematical & Modeling Limitations

1. **Constant-Vol vs Stochastic-Vol Regime Separation**:
   - BSM, CRR Binomial, GBM Monte Carlo, LSMC, and Crank-Nicolson PDE assume constant volatility $\sigma$, constant rate $r$, and continuous dividend yield $q$. They are not expected to match Heston stochastic-volatility prices numerically when vol-of-vol $\xi > 0$ or $\rho \ne 0$; `Benchmark Lab` reports these regimes explicitly against their own closed-form/lattice benchmarks.
2. **Surface SVI / Joint SSVI**:
   - Raw SVI calibrates slices independently without cross-maturity constraints.
   - Joint Power-Law SSVI enforces non-decreasing $\theta_T$ and applies soft Theorem 4.2 sufficient penalties during calibration when enabled; soft penalties do **not** mathematically guarantee an arbitrage-free fit under arbitrary adversarial inputs, so static butterfly $g(k) \ge 0$ and calendar monotonicity are explicitly verified post-calibration and flagged in `arbitrage_report`.
3. **Heston Numerical Trade-offs**:
   - Adaptive `quad` characteristic-function integration assumes smooth decay over $[0, u_{\max}]$; extreme very-short expiries ($T < 1\text{d}$) or near-unit $|\rho|$ can require higher upper integration limits.
   - Full-Truncation Euler Monte Carlo discretizes time over a finite `mc_steps` grid and is a time-discretized approximation (with negative-variance clamping telemetry), converging toward exact continuous-time dynamics as `mc_steps` and `mc_paths` increase rather than being an exact scheme.
   - Heston calibration uses local trust-region optimization from bounded multi-start/user guesses and may converge to local minima on flat/ill-posed single-expiry option slices.
4. **Longstaff-Schwartz & Crank-Nicolson PDE**:
   - LSMC regression over finite polynomial/Laguerre basis introduces slight low bias relative to dynamic programming on discrete exercise dates.
   - PDE spatial grid truncation $[0, S_{\max}]$ enforces asymptotic Dirichlet boundary conditions and emits high-Peclet warnings when advection dominates diffusion.
5. **Portfolio Risk, VaR & Rolling Backtesting**:
   - Parametric VaR/ES uses a linear Delta-Normal approximation and ignores Gamma convexity.
   - Single-return-series rolling VaR backtesting shifts single-underlying spot risk across the backtest window using historical/synthetic log returns while holding implied volatility fixed (volatility surface shocks are analyzed separately in Scenario Analysis / Heston).

## Engineering & Runtime Environment Notes

- **No Live Market Feeds**: VOLT v1.0.0 operates on user-entered contract parameters, uploaded CSV files, and clearly labelled synthetic generators.
- **Browser MCP File-Picker Root Restriction**: Automated Chrome DevTools MCP `upload_file` denied access to temporary CSV files located outside its configured MCP workspace root; therefore, browser QA verified UI upload errors via mocked file-input tests (`Vitest` `Phase3.test.tsx`) and exercised live end-to-end Docker CSV ingestion (`valid_multi_asset_chain.csv` & `bad_crossed_chain.csv`) directly via HTTP multipart requests through the Nginx proxy (`/api/v1/datasets/option-chain/upload`), followed by browser inspection of the uploaded multi-asset dataset inside `Dataset Manager` and `IV Surface Lab`.
- **Docker Default Port Configuration**: Because another unrelated service on the host occupied port `8000`, `docker-compose.yml` defaults the host backend binding to `127.0.0.1:${VOLT_BACKEND_PORT:-8001}:8000` while frontend Nginx listens on `127.0.0.1:${VOLT_FRONTEND_PORT:-3000}:80` and proxies `/api/`, `/docs`, `/redoc`, and `/openapi.json` to `backend:8000`.
- **Browser Asset Notes**: Vite emits a standard bundle-size notice for the lazy-loaded `plotly-vendor` chunk (`1,762.40 kB`, `568.49 kB` gzip), intentionally code-split so it loads only when visiting `IV Surface Lab`.
