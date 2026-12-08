# VOLT — Derivatives Pricing, Volatility & Risk Research Engine (`v1.0.0`)

VOLT is an institutional-style quantitative derivatives pricing, stochastic volatility calibration, arbitrage-aware volatility surface, numerical PDE/Monte Carlo benchmarking, and look-ahead-free risk backtesting research workstation built with FastAPI, NumPy, SciPy, Pandas, SQLite, React, TypeScript, Tailwind CSS, Recharts, and Plotly.

## Implemented Capabilities (`v1.0.0`)

### Phase 1 Core Valuation & Analytics (Hardened in Phase 1.1)
- **Options Pricing Engine**: Dividend-adjusted Black-Scholes-Merton (European) and overflow-safe vectorized Cox-Ross-Rubinstein binomial trees (European & American) with convergence diagnostics and $T=0$/$\sigma=0$ boundary limits.
- **Greeks & Sensitivities**: Analytical Delta, Gamma, Vega (per +1% pt vol), Theta (daily $/365$ & annualized), and Rho (per +1% pt rate) cross-checked against central finite differences, with sweeps over Spot, Volatility, and Time to Maturity.
- **Implied Volatility Solver**: European no-arbitrage bound enforcement + bracket-safeguarded Newton-Raphson with Brent's method fallback (`brentq`).
- **Strategy Payoff & Net P/L Engine**: 11 named strategies plus custom option/stock legs with explicit contract multipliers, exact analytical breakevens, max profit/loss, and overlay comparisons.
- **Historical Volatility & Provenance**: Log-return realized volatility across rolling windows with strict CSV validation and SHA-256 checksums.

### Phase 2 Numerical Solvers & Portfolio Risk
- **Implied Volatility Surface & Raw SVI (`IV Surface Lab`)**: Multi-strike/multi-expiry IV extraction, PCHIP total-variance interpolation, interactive 3D Plotly surface, per-slice Raw SVI calibration, Gatheral butterfly ($g(k) \ge 0$) and calendar-spread arbitrage diagnostics.
- **Monte Carlo Pricing (`Monte Carlo Lab`)**: Vectorized risk-neutral GBM pricing comparing Standard, Antithetic ($+Z, -Z$), and Control-Variate ($e^{-rT} S_T$) estimators with measured variance reduction ratios, 95% confidence intervals, convergence plots, and terminal spot histograms.
- **American Option Monte Carlo (`American Options`)**: Longstaff-Schwartz Least Squares Monte Carlo (LSMC) with Laguerre or Polynomial bases, early-exercise path fraction diagnostics, and CRR/BSM benchmark comparison.
- **Finite-Difference PDE (`PDE Pricing Lab`)**: Crank-Nicolson solver with Rannacher startup smoothing, `scipy.linalg.solve_banded` tridiagonal inversion, PSOR free-boundary constraint for American options, grid Peclet diagnostics, and multi-resolution convergence checks.
- **Portfolio Risk & Scenarios (`Portfolio Risk Lab`)**: Multi-position option/stock valuation, underlying-grouped Delta/Gamma/Vega/Theta/Rho aggregation, scenario shocks vs Taylor approximations, and 2D Spot $\times$ Volatility stress heatmaps.
- **VaR & Expected Shortfall (`VaR & ES Lab`)**: Historical Simulation, Parametric (Delta-Normal), and full-repricing Monte Carlo VaR/ES under a documented loss-positive convention ($L = -\Delta V$).

### Phase 3 Release (`v1.0.0`) Quantitative & Engineering Engines
- **Joint Power-Law SSVI (`IV Surface Lab`)**: Joint cross-maturity SSVI calibration enforcing monotone non-decreasing $\theta_T$ and soft Theorem 4.2 sufficient penalties with explicit separation from post-calibration numerical $g(k) \ge 0$ and calendar checks, Raw SVI vs SSVI comparison, residual charts, and 3D `Observed PCHIP` / `Joint SSVI` mode switch.
- **Heston Stochastic Volatility (`Heston SV Lab`)**: Albrecher et al. (2007) "Little Heston Trap" Characteristic Function pricing (`quad` + Put-Call parity), Antithetic Full-Truncation Euler Monte Carlo with Feller condition ($2\kappa\theta > \xi^2$) diagnostics & convergence curves, and bounded nonlinear least-squares calibration to cross-sectional option quotes.
- **Multi-Asset Option-Chain Manager (`Dataset Manager`)**: Multi-asset (`SYNTH_EQ_A` / `SYNTH_EQ_B`), multi-date CSV ingestion (`10 MB` cap with HTTP `413`, sanitized filenames, `mid` vs `last_price` policy, crossed bid/ask & duplicate checks), underlying & observation-date filtering, and per-contract BSM IV extraction.
- **Look-Ahead-Free Rolling VaR & ES Backtest (`VaR & ES Lab`)**: Strictly past rolling estimation window ($[t - W, t - 1]$) with Kupiec (1995) $\text{LR}_{\text{uc}}$, Christoffersen (1998) Markov Independence $\text{LR}_{\text{ind}}$ & Conditional Coverage $\text{LR}_{\text{cc}}$, Acerbi-Szekely $Z_2$ ES tail diagnostics, timeline visualization, and CSV report export.
- **Cross-Model Benchmark Suite (`Benchmark Lab`)**: 9-solver comparison (`BSM EU`, `CRR EU`, `MC CV`, `PDE EU`, `CRR AM`, `LSMC AM`, `PDE AM`, `Heston CF`, `Heston MC`) separating constant-vol and stochastic-vol regimes with measured CPU runtimes and error tolerances.
- **Experiment Reproducibility & Hardening (`Experiments`)**: Measured `runtime_ms` persistence, CSV/JSON export (`/api/v1/experiments/export`), and one-click immutable experiment reproduction (`/api/v1/experiments/{id}/reproduce`).

## Quick Start (Local Development)

### 1. Backend (FastAPI + Python 3.10+)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
Swagger UI: `http://127.0.0.1:8000/docs`

### 2. Frontend (React + Vite + TypeScript)
```powershell
cd frontend
npm install
npm run dev
```
Application URL: `http://127.0.0.1:5173`

### 3. Docker Compose
```powershell
docker compose up --build
```

## Verification Commands
```powershell
# Backend
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\python.exe -m pytest tests -v

# Frontend
cd frontend
npm run typecheck
npm run lint
npm run test
npm run build
```

## Documentation
- [Architecture](docs/ARCHITECTURE.md)
- [Mathematical Models](docs/MATHEMATICAL_MODELS.md)
- [API Reference](docs/API_REFERENCE.md)
- [Testing & Verification](docs/TESTING.md)
- [Phase 1.1 Audit Report](docs/PHASE1_AUDIT_REPORT.md)
- [Phase 2 Report](docs/PHASE2_REPORT.md)
- [Phase 3 Report](docs/PHASE3_REPORT.md)
- [Release Notes (v1.0.0)](docs/RELEASE_NOTES.md)
- [Security & Resource Hardening](docs/SECURITY.md)
- [Contributing Guide](docs/CONTRIBUTING.md)
- [Known Limitations](docs/KNOWN_LIMITATIONS.md)
