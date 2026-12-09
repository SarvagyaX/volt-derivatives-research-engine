# VOLT — Derivatives Pricing, Volatility & Risk Research Engine (`v1.0.0`)

[![CI](https://github.com/SarvagyaX/volt-derivatives-research-engine/actions/workflows/ci.yml/badge.svg)](https://github.com/SarvagyaX/volt-derivatives-research-engine/actions/workflows/ci.yml)

VOLT is an institutional-style quantitative derivatives pricing, stochastic volatility calibration, arbitrage-aware volatility surface, numerical PDE/Monte Carlo benchmarking, and look-ahead-free risk backtesting research workstation built with FastAPI, NumPy, SciPy, Pandas, SQLAlchemy (Neon PostgreSQL in production / SQLite locally), React, TypeScript, Tailwind CSS, Recharts, and Plotly.

## Live Production Deployment

- **Live Demo / Frontend**: https://volt-derivatives.vercel.app
- **Backend API**: https://volt-derivatives-api.onrender.com
- **API Documentation (Swagger UI)**: https://volt-derivatives-api.onrender.com/docs
- **Readiness Endpoint**: https://volt-derivatives-api.onrender.com/api/v1/ready
- **Source Code**: https://github.com/SarvagyaX/volt-derivatives-research-engine

### Production Architecture & Technology Stack
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, Recharts, Plotly.js (`plotly.js-gl3d-dist-min`) hosted on **Vercel Hobby** (`frontend/vercel.json`, `VITE_API_BASE_URL`).
- **Backend**: Python 3.10, FastAPI, NumPy, SciPy, Pandas, SQLAlchemy 2.0 hosted on **Render Free Web Service** (`render.yaml`, `backend/.python-version`).
- **Database**: **Neon Free PostgreSQL 16** (SSL Direct connection via `VOLT_DATABASE_URL`, with SQLite fallback for local development and Docker Compose).
- **CI/CD**: GitHub Actions (`.github/workflows/ci.yml` & `.github/workflows/deploy.yml`).
- **Production Environment Variables** *(names only)*: `VOLT_ENV`, `VOLT_LOG_LEVEL`, `VOLT_DATABASE_URL`, `VOLT_CORS_ORIGINS`, `VITE_API_BASE_URL`. See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for deployment details and free-tier cold-start behavior.

### Production Screenshots
![VOLT Overview](docs/screenshots/01-overview.png)
![VOLT IV Surface SSVI](docs/screenshots/02-iv-surface.png)
![VOLT Heston SV](docs/screenshots/03-heston-sv.png)
![VOLT VaR Backtesting](docs/screenshots/04-var-backtest.png)

## Implemented Capabilities (`v1.0.0`)

### Core Valuation & Greeks
- **Options Pricing Engine**: Dividend-adjusted Black-Scholes-Merton (European) and overflow-safe vectorized Cox-Ross-Rubinstein binomial trees (European & American) with convergence diagnostics and $T=0$/$\sigma=0$ boundary limits.
- **Greeks & Sensitivities**: Analytical Delta, Gamma, Vega (per +1% pt vol), Theta (daily $/365$ & annualized), and Rho (per +1% pt rate) cross-checked against central finite differences, with sweeps over Spot, Volatility, and Time to Maturity.
- **Implied Volatility Solver**: European no-arbitrage bound enforcement + bracket-safeguarded Newton-Raphson with Brent's method fallback (`brentq`).
- **Strategy Payoff & Net P/L Engine**: 11 named strategies plus custom option/stock legs with explicit contract multipliers, exact analytical breakevens, max profit/loss, and overlay comparisons.

### Volatility Surfaces, Heston SV & Multi-Asset Ingestion
- **IV Surface, Raw SVI & Joint Power-Law SSVI (`IV Surface Lab`)**: Multi-strike/multi-expiry IV extraction, PCHIP total-variance interpolation, interactive 3D Plotly surface (`Observed PCHIP` and `Joint SSVI` toggle), per-slice Raw SVI calibration, Joint Power-Law SSVI fitting with soft Theorem 4.2 penalties separated from post-calibration Gatheral $g(k) \ge 0$ and calendar checks.
- **Heston Stochastic Volatility (`Heston SV Lab`)**: Albrecher et al. (2007) "Little Heston Trap" Characteristic Function pricing (`quad` + Put-Call parity), Antithetic Full-Truncation Euler Monte Carlo with Feller condition ($2\kappa\theta > \xi^2$) diagnostics & convergence curves, and bounded nonlinear least-squares calibration.
- **Multi-Asset Option-Chain & Historical CSV Manager (`Dataset Manager` & `Volatility Lab`)**: Multi-asset (`SYNTH_EQ_A` / `SYNTH_EQ_B`), multi-date CSV ingestion (`10 MB` cap with HTTP `413`, sanitized filenames, `mid` vs `last_price` policy, crossed bid/ask & duplicate checks), underlying & observation-date filtering, SHA-256 checksums, and per-contract BSM IV extraction.

### Numerical Solvers, Portfolio Risk & Reproducibility
- **Monte Carlo, LSMC & Crank-Nicolson PDE**: Standard/Antithetic/Control-Variate GBM Monte Carlo, Longstaff-Schwartz American Monte Carlo, Rannacher-smoothed Crank-Nicolson PDE (+ PSOR American), and a 9-solver **Benchmark Lab** comparing constant-vol vs stochastic-vol regimes with measured CPU runtimes.
- **Portfolio Risk & Rolling VaR/ES Backtesting (`Portfolio Risk Lab` & `VaR & ES Lab`)**: Multi-position valuation, underlying-grouped Greeks, 2D Spot $\times$ Volatility stress matrices, Historical/Parametric/MC VaR & ES ($L = -\Delta V$), and strictly past-window rolling backtesting (`returns[t - W : t]`) with Kupiec $\text{LR}_{\text{uc}}$, Christoffersen Markov $\text{LR}_{\text{ind}} / \text{LR}_{\text{cc}}$, and Acerbi-Szekely $Z_2$ ES tail diagnostics.
- **Experiment Registry (`Experiments`)**: Immutable SQLite experiment records tracking parameters, dataset checksums, seeds, measured `runtime_ms`, CSV/JSON export, and deterministic `/experiments/{id}/reproduce`.

## Quick Start (Windows PowerShell)

### Option A: Docker Compose (Recommended — Production Containers)

1. Clone the repository and review `.env.example`:
   ```powershell
   git clone https://github.com/SarvagyaX/volt-derivatives-research-engine.git
   cd volt-derivatives-research-engine
   ```
2. Build and start the containerized backend (`127.0.0.1:8001` by default to avoid host port `8000` collisions) and Nginx frontend (`127.0.0.1:3000`):
   ```powershell
   docker compose up --build -d --wait
   docker compose ps
   ```
3. Access the running Docker application:
   - **Frontend Terminal UI**: `http://127.0.0.1:3000`
   - **Swagger OpenAPI UI (via Nginx proxy)**: `http://127.0.0.1:3000/docs`
   - **Direct Backend Health**: `http://127.0.0.1:8001/api/v1/health`
   - **Persistent SQLite Volume**: `volt_data:/app/data/volt.db` survives `docker compose restart` and `docker compose down; docker compose up -d`.
4. Stop containers without deleting persisted data:
   ```powershell
   docker compose down
   ```

> **Port Override Troubleshooting**: If another local project already occupies port `8000` or `3000`, set `VOLT_BACKEND_PORT` or `VOLT_FRONTEND_PORT` in `.env` (see [.env.example](.env.example)) before running `docker compose up -d`.

### Option B: Local Development (Without Docker)

#### 1. Backend (FastAPI + Python 3.10+)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
- Swagger UI: `http://127.0.0.1:8000/docs`

#### 2. Frontend (React + Vite + TypeScript)
```powershell
cd frontend
npm install
npm run dev
```
- Application URL: `http://127.0.0.1:5173` (Vite proxies `/api`, `/docs`, `/redoc`, and `/openapi.json` to `127.0.0.1:8000`).

### Loading Demo Data in the UI
- Navigate to **Dataset Manager** and click **Generate Multi-Asset Demo (SYNTH_EQ_A / B)** (synthetic `144`-contract option chain across two assets and four maturities) or upload a structured CSV.
- Navigate to **Volatility Lab** and click **Generate Synthetic Demo Series** to create a `252`-day historical GBM closing series for realized volatility and rolling VaR backtesting.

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
