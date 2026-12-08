# VOLT — Phase 1.1 Independent Audit & Hardening Report

## 1. Audit Scope

An independent mathematical, engineering, UI, and bundle performance audit was conducted across all Phase 1 modules prior to Phase 2 implementation.

## 2. Mathematical Audit Findings & Fixes

| Module | Audited Aspect | Finding & Fix |
| --- | --- | --- |
| **Black-Scholes-Merton** | Call/Put equations, $q$, parity, $T=0$, $\sigma=0$, negative rates, deep ITM/OTM | Verified against Hull benchmark, `math.erf` reference, put-call parity, and no-arbitrage bounds. Added explicit tests for negative interest rates ($r = -0.02$) and extreme moneyness. |
| **CRR Binomial** | $u, d, p$, discounting, $q$, early exercise, invalid $p$, high-step stability | **Defect fixed**: `np.power(u, 2*up_moves - steps)` could overflow float64 (`inf * 0 = nan`) at high step counts with large $\sigma\sqrt{T}$. Replaced with log-space `np.exp(np.clip(log_s + (2*up_moves - steps)*log_u, -700, 700))`. Added high-step (`N=3000`) stability and invalid-probability tests. |
| **Greeks** | Analytical $\Delta, \Gamma, \nu, \Theta, \rho$ vs central finite differences, units, expiry & $\sigma \approx 0$ | Verified exact match against finite differences across calls/puts and $q > 0$; Vega/Rho reported per $+1$ percentage point ($+0.01$); Theta reported both daily ($/365$) and annualized. |
| **Implied Volatility** | Bounds, Newton-Raphson safeguards, Brent fallback, extreme $\sigma$ | **Hardening**: Lowered bracket floor `vol_low` from `1e-8` to `1e-12` (with `0.0` fallback) and ensured Brent fallback uses `max(max_iterations, 100)` iterations. Added extreme volatility recovery tests ($\sigma \in \{0.02, 2.5, 6.0\}$) under negative rates. |
| **Strategy Engine** | Multi-leg payoff vs net P/L, multipliers, stock+option legs, breakevens | Verified all 11 presets and mixed-multiplier portfolios analytically. |
| **Historical Volatility** | Log returns, `ddof=1` vs `ddof=0`, annualization, rolling alignment, CSV validation | Verified exact return-to-date alignment (`N - w` valid points for `N` prices) and all CSV rejection rules. |

## 3. Performance, Favicon & UI Hardening

- **Route Lazy-Loading & Code Splitting**: Converted all page imports in `frontend/src/App.tsx` to `React.lazy` with `<Suspense>` and configured `manualChunks` in `frontend/vite.config.ts`. Initial entry JS dropped from **744.79 kB** (`216.21 kB` gzip) to **44.24 kB** (`14.49 kB` gzip).
- **Favicon Fix**: Added `frontend/public/favicon.svg` and `<link rel="icon" type="image/svg+xml" href="/favicon.svg" />` in `frontend/index.html`, eliminating the browser's `/favicon.ico` `404` request.
- **Docker Healthcheck**: Added `HEALTHCHECK` and `/app/data` directory creation in `backend/Dockerfile`.
- **Frontend Test Expansion**: Expanded frontend tests from 4 to 9 specs covering Pricing non-step-aligned submissions, Greeks explicit unit labels, IV rejection banners, Strategy leg addition, Volatility CSV upload & empty state, HTTP `422` alerts, mobile drawer, and all Phase 2 labs.
