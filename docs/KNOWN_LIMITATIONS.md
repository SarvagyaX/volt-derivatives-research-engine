# VOLT — Known Limitations & Scope Boundaries (`v1.0.0`)

## Mathematical & Modeling Limitations

1. **Constant-Vol vs Stochastic-Vol Regime Separation**:
   - BSM, CRR Binomial, GBM Monte Carlo, LSMC, and Crank-Nicolson PDE assume constant volatility $\sigma$, constant rate $r$, and continuous dividend yield $q$. They are not expected to match Heston stochastic-volatility prices numerically when vol-of-vol $\xi > 0$ or $\rho \ne 0$; `Benchmark Lab` reports these regimes explicitly against their own closed-form/lattice benchmarks.
2. **Surface SVI / Joint SSVI**:
   - Raw SVI calibrates slices independently without cross-maturity constraints.
   - Joint Power-Law SSVI enforces non-decreasing $\theta_T$ and soft Theorem 4.2 sufficient penalties during calibration when enabled; however, under heavily inverted/noisy synthetic quotes with constraints turned off, static butterfly or calendar violations can still arise and are flagged explicitly by post-calibration grid diagnostics rather than silently suppressed.
3. **Heston Numerical Trade-offs**:
   - Adaptive `quad` characteristic-function integration assumes smooth decay over $[0, u_{\max}]$; extreme very-short expiries ($T < 1\text{d}$) or near-unit $|\rho|$ can require higher upper integration limits.
   - Full-Truncation Euler Monte Carlo discretizes time over a finite `mc_steps` grid (strong/weak discretization bias remains small at `steps >= 80` and decreases with finer grids).
   - Heston calibration uses local trust-region optimization from bounded multi-start/user guesses and may converge to local minima on flat/ill-posed single-expiry option slices.
4. **Longstaff-Schwartz & Crank-Nicolson PDE**:
   - LSMC regression over finite polynomial/Laguerre basis introduces slight low bias relative to dynamic programming on discrete exercise dates.
   - PDE spatial grid truncation $[0, S_{\max}]$ enforces asymptotic Dirichlet boundary conditions and emits high-Peclet warnings when advection dominates diffusion.
5. **Portfolio Risk, VaR & Rolling Backtesting**:
   - Parametric VaR/ES uses a linear Delta-Normal approximation and ignores Gamma convexity.
   - Single-return-series rolling VaR backtesting shifts single-underlying spot risk across the backtest window using historical/synthetic log returns while holding implied volatility fixed (volatility surface shocks are analyzed separately in Scenario Analysis / Heston).

## Engineering & Runtime Environment Notes

- **No Live Market Feeds**: VOLT v1.0.0 operates on user-entered contract parameters, uploaded CSV files, and clearly labelled synthetic generators.
- **Docker Daemon Availability**: `docker compose config --quiet` passed and `docker-compose.yml` was updated to wait on backend healthchecks (`condition: service_healthy`), but full container image building (`docker compose up --build`) could not execute locally because the Docker Desktop Linux engine pipe (`//./pipe/dockerDesktopLinuxEngine`) was offline in this Windows environment.
- **Browser File-Picker Root Restriction**: Automated MCP browser tooling (`mcp_chrome_devtools_upload_file`) denied access to temporary CSV files stored outside its configured MCP workspace root; consequently, CSV ingestion was verified via **backend `pytest` `TestClient` uploads**, **frontend Vitest file-input change tests (`Phase3.test.tsx`)**, and **interactive browser verification of multi-asset option chains, filtering, IV extraction, and SQLite reload persistence** using the in-app multi-asset generator.
- **Browser Asset Notes**: Vite emits a standard bundle-size notice for the lazy-loaded `plotly-vendor` chunk (`1,762.40 kB`, `568.49 kB` gzip), intentionally code-split so it loads only on `IV Surface Lab`.
