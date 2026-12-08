# VOLT — System Architecture (v1.0.0)

## Overview

VOLT is a decoupled quantitative derivatives research workstation separating pure mathematical solvers from FastAPI transport, SQLite persistence, and a lazy-loaded React/TypeScript terminal UI.

## Backend Structure (`backend/`)

```text
backend/app/
├── api/
│   ├── routes.py                  # Phase 1 /api/v1 routes & overview (v1.0.0)
│   ├── phase2_routes.py           # Phase 2 /api/v1 routes
│   └── phase3_routes.py           # Phase 3 SSVI, Heston, Inspector, Backtest, Benchmark, Export/Reproduce
├── core/
│   ├── config.py                  # pydantic-settings configuration (v1.0.0, 10 MB upload cap)
│   ├── database.py                # SQLAlchemy engine, safe SQLite migration (runtime_ms), session dep
│   └── logging.py                 # Structured single-line JSON logger
├── models/
│   └── entities.py                # CalculationRecord, DatasetRecord, ExperimentRecord
├── schemas/
│   ├── api.py                     # Phase 1 Pydantic v2 request/response contracts
│   ├── phase2.py                  # Phase 2 + SSVI Pydantic v2 request/response contracts
│   └── phase3.py                  # Phase 3 Heston, Inspector, Rolling Backtest, Benchmark contracts
├── services/
│   ├── pricing/                   # BSM, CRR Binomial, Comparison, Shared Validation
│   ├── greeks/                    # Analytical & Finite-Difference BSM Greeks + Sweeps
│   ├── implied_volatility/        # Safeguarded Newton-Raphson + Brent Solver
│   ├── analytics/                 # Multi-leg Payoff/P&L Engine & Historical Volatility
│   ├── surfaces/                  # IV Surface extraction, PCHIP, Raw SVI & Joint Power-Law SSVI
│   ├── heston/                    # Albrecher "Little Heston Trap" CF, Full-Truncation MC, Calibration
│   ├── monte_carlo/               # GBM Standard, Antithetic & Control-Variate MC
│   ├── american/                  # Longstaff-Schwartz American Monte Carlo (LSMC)
│   ├── pde/                       # Rannacher-smoothed Crank-Nicolson + PSOR PDE Solver
│   ├── portfolio/                 # Multi-position Valuation, Greeks, Scenarios & Stress Matrix
│   ├── risk/                      # Historical/Parametric/MC VaR & ES + Look-Ahead-Free Rolling Backtesting
│   ├── benchmarks/                # Cross-Model 9-Solver Comparison & Measured Runtime Profiler
│   └── data/                      # Strict CSV Validators, Filename Sanitization, Synthetic Demos & SQLite Repo
└── main.py                        # FastAPI app, tightened CORS, security headers, 413 handling
```

## Frontend Structure (`frontend/src/`)

- **Layout & Navigation**: `components/layout/TerminalShell.tsx` organizes **17 lazy-loaded pages** across 4 groups (`Core Valuation`, `Volatility & Surface`, `Numerical Solvers`, `Risk & Research`) with a responsive tablet/mobile drawer.
- **Code Splitting**: `App.tsx` wraps all 17 page modules in `React.lazy` + `Suspense`; `vite.config.ts` splits `react-vendor`, `recharts-vendor`, `motion-vendor`, and `plotly-vendor` (loaded solely on `IV Surface Lab`).
- **Visualizations**:
  - `Recharts`: Convergence plots, sensitivity curves, payoff/P&L diagrams, realized volatility series, SVI/SSVI fits & residuals, Heston smile fit & MC convergence, rolling VaR/ES backtest timelines, cross-model runtime bars, and Monte Carlo / VaR loss histograms.
  - `Plotly (plotly.js-gl3d-dist-min)`: Interactive 3D implied volatility surface (`Observed PCHIP` and `Joint SSVI` toggle in `components/charts/PlotlySurfaceChart.tsx`).
  - `RiskStressHeatmap`: Custom diverging 2D Spot $\times$ Volatility P/L matrix (`components/charts/RiskStressHeatmap.tsx`).
