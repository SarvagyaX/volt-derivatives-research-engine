# VOLT — Mathematical Models & Numerical Methods (v1.0.0)

## 1. Black-Scholes-Merton (European Options)
Dividend-adjusted BSM equations (`backend/app/services/pricing/black_scholes.py`):
$$C = S e^{-qT} N(d_1) - K e^{-rT} N(d_2), \qquad P = K e^{-rT} N(-d_2) - S e^{-qT} N(-d_1)$$
$$d_1 = \frac{\ln(S/K) + (r - q + \tfrac{1}{2}\sigma^2)T}{\sigma\sqrt{T}}, \qquad d_2 = d_1 - \sigma\sqrt{T}$$
Handles $T=0$ (intrinsic) and $\sigma=0$ (discounted forward) safely.

## 2. Cox-Ross-Rubinstein (CRR) Binomial Lattice
Implemented in `backend/app/services/pricing/binomial.py` in log-space (`np.exp(np.clip(log_s + (2*j - n)*log_u, -700, 700))`) to prevent overflow at high step counts ($N \le 5000$), enforcing $p \in [0, 1]$ and supporting American early exercise.

## 3. Greeks & Units
Implemented in `backend/app/services/greeks/analytical.py`:
- **Delta / Gamma**: per $+\$1.00$ spot move.
- **Vega**: per $+1$ percentage-point ($+0.01$) volatility increase.
- **Theta**: reported both **daily** ($\Theta_{\text{annual}} / 365$) and **annualized**.
- **Rho**: per $+1$ percentage-point ($+0.01$) risk-free rate increase.

## 4. Implied Volatility Solver
Implemented in `backend/app/services/implied_volatility/solver.py`: validates European no-arbitrage bounds, runs bracket-clamped Newton-Raphson down to `vol_low=1e-12`, and falls back to bounded `scipy.optimize.brentq`.

## 5. Implied Volatility Surface, Raw SVI & Joint Power-Law SSVI
Implemented in `backend/app/services/surfaces/`:
- **Raw SVI** (`svi.py`): $w(k) = a + b\left(\rho(k - m) + \sqrt{(k - m)^2 + \sigma^2}\right)$ calibrated per maturity slice against log-forward moneyness $k = \ln(K / F)$.
- **Joint Power-Law SSVI** (`ssvi.py`):
  $$w(k, \theta_T) = \frac{\theta_T}{2}\left(1 + \rho\,\varphi(\theta_T)k + \sqrt{(\varphi(\theta_T)k + \rho)^2 + (1 - \rho^2)}\right), \qquad \varphi(\theta) = \eta\,\theta^{-\gamma}(1 + \theta)^{-(1-\gamma)}$$
  Distinguishes **in-calibration constraints** (monotone non-decreasing $\theta_T$ via non-negative increments, $|\rho| < 1$, Gatheral-Jacquier Theorem 4.2 sufficient penalties $\theta\varphi(\theta)(1+|\rho|) < 4$ and $\theta\varphi(\theta)^2(1+|\rho|) \le 4$) from **post-calibration numerical verification** (grid-level Gatheral $g(k) \ge 0$ and calendar difference checks).

## 6. Heston Stochastic Volatility Engine
Implemented in `backend/app/services/heston/`:
$$\mathrm{d}S_t = (r - q) S_t\,\mathrm{d}t + \sqrt{v_t} S_t\,\mathrm{d}W_t^{(1)}, \qquad \mathrm{d}v_t = \kappa(\theta - v_t)\,\mathrm{d}t + \xi\sqrt{v_t}\,\mathrm{d}W_t^{(2)}, \qquad \mathbb{E}[\mathrm{d}W^{(1)}\mathrm{d}W^{(2)}] = \rho\,\mathrm{d}t$$
- **Characteristic Function (`model.py`)**: Albrecher et al. (2007) "Little Heston Trap" representation integrated via adaptive `scipy.integrate.quad`, with put pricing obtained via exact dividend-adjusted Put-Call Parity. Reports Feller condition ratio $2\kappa\theta / \xi^2$.
- **Monte Carlo (`model.py`)**: Antithetic correlated Brownian draws with Full-Truncation Euler scheme ($\tilde{v} = \max(v_t, 0)$ inside drift/diffusion and final clamping) and clamped negative-variance frequency diagnostics.
- **Calibration (`calibration.py`)**: Bounded Trust-Region Reflective nonlinear least squares against cross-sectional call/put market prices.

## 7. Monte Carlo, Longstaff-Schwartz (LSMC) & Crank-Nicolson PDE
- **European GBM** (`services/monte_carlo/pricer.py`): compares Standard MC, Antithetic Variates $(+Z, -Z)$, and Control Variate ($X = e^{-rT} S_T$).
- **American LSMC** (`services/american/longstaff_schwartz.py`): backward induction regressing discounted continuation values on ITM paths using Laguerre or monomial bases.
- **Crank-Nicolson PDE** (`services/pde/crank_nicolson.py`): Rannacher startup (4 implicit Euler half-steps) followed by Crank-Nicolson via `scipy.linalg.solve_banded` (European) or Projected SOR ($\omega = 1.2$, American free-boundary).

## 8. Portfolio Risk, VaR/ES & Rolling Out-of-Sample Backtesting
- **Portfolio Risk & VaR/ES** (`services/portfolio/risk_engine.py`, `services/risk/var_es.py`): Loss-positive convention ($L = -\Delta V$), underlying-bucketed Greeks, Delta-Normal Parametric vs full-repricing Historical/Monte Carlo VaR & ES.
- **Rolling Backtesting** (`services/risk/backtesting.py`): Strictly look-ahead-free window $\text{returns}[t - W : t]$ predicting day-$t$ $\text{VaR}_t, \text{ES}_t$ scored against day-$t$ nonlinear repriced loss $L_t$. Computes:
  - **Kupiec (1995) POF**: $\text{LR}_{\text{uc}} \sim \chi^2(1)$ unconditional coverage test.
  - **Christoffersen (1998) Markov Tests**: transition counts $(n_{00}, n_{01}, n_{10}, n_{11})$, independence $\text{LR}_{\text{ind}} \sim \chi^2(1)$, and conditional coverage $\text{LR}_{\text{cc}} = \text{LR}_{\text{uc}} + \text{LR}_{\text{ind}} \sim \chi^2(2)$.
  - **Expected Shortfall Tail Diagnostics**: realized-loss-to-predicted-ES ratio on exception days and Acerbi-Szekely $Z_2$ tail statistic.
