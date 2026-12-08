# Contributing to VOLT

Thank you for contributing to **VOLT — Derivatives Pricing, Volatility & Risk Research Engine**.

## Architectural Principles

1. **Separate Mathematics from I/O**:
   - Keep quantitative pricing, volatility, Heston, PDE, and risk algorithms inside `backend/app/services/` as pure Python/NumPy/SciPy modules without FastAPI or SQLAlchemy imports.
2. **Independent Numerical Cross-Validation**:
   - Every new pricing or risk model must be verified against an independent reference implementation (e.g., BSM closed form, finite differences, Put-Call parity, characteristic function vs Monte Carlo, CRR vs PDE) in `backend/tests/`.
3. **Transparent Labeling & Sign Conventions**:
   - Clearly label synthetic data (`is_synthetic = True`) in both API responses and UI alerts.
   - Document units explicitly (e.g., daily Theta `/ 365`, Vega per `+0.01`, loss-positive `L = -ΔV` VaR/ES).
4. **Repository Hygiene**:
   - Never commit runtime artifacts (`*.db`, `.venv/`, `node_modules/`, `frontend/dist/`, `.env`).

## Local Verification Checklist

Before committing changes, run all backend and frontend quality gates:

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
