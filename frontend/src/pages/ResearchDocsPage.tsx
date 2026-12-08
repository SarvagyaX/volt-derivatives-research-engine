import { ExternalLink } from 'lucide-react';
import { Badge } from '@/components/ui/Badge';
import { Panel } from '@/components/ui/Panel';

export function ResearchDocsPage() {
  return (
    <div className="space-y-4">
      <Panel
        title="Mathematical Specifications & API Reference"
        subtitle="v1.0.0 modeling assumptions, closed-form & stochastic-vol equations, numerical methods, and backtest conventions"
        actions={
          <div className="flex gap-2">
            <a
              href={`${(import.meta.env.VITE_API_BASE_URL || '').replace(/\/api\/v1\/?$/, '')}/docs`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded border border-volt-accent/40 bg-volt-accent/10 px-2.5 py-1 text-xs font-medium text-volt-accent hover:bg-volt-accent/20"
            >
              Swagger UI <ExternalLink className="h-3 w-3" />
            </a>
            <a
              href={`${(import.meta.env.VITE_API_BASE_URL || '').replace(/\/api\/v1\/?$/, '')}/redoc`}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 rounded border border-volt-border bg-volt-elevated px-2.5 py-1 text-xs font-medium text-volt-text hover:border-slate-500"
            >
              ReDoc <ExternalLink className="h-3 w-3" />
            </a>
          </div>
        }
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">1. Black-Scholes-Merton (BSM)</h3>
              <Badge variant="accent">European</Badge>
            </div>
            <p className="text-volt-muted">
              Dividend-adjusted European pricing assuming geometric Brownian motion, constant
              risk-free rate r, continuous dividend yield q, and constant volatility σ:
            </p>
            <pre className="mt-2 overflow-x-auto rounded bg-volt-panel p-2.5 font-mono text-[11px] text-sky-300">
{`C = S·e^(-qT)·N(d1) - K·e^(-rT)·N(d2)
P = K·e^(-rT)·N(-d2) - S·e^(-qT)·N(-d1)
d1 = [ln(S/K) + (r - q + 0.5·σ²)T] / (σ√T)
d2 = d1 - σ√T`}
            </pre>
            <p className="mt-2 text-[11px] text-slate-400">
              Boundary handling: T = 0 returns exact intrinsic value; σ = 0 returns discounted
              deterministic forward payoff.
            </p>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">2. Cox-Ross-Rubinstein (CRR) Tree</h3>
              <Badge variant="success">European &amp; American</Badge>
            </div>
            <p className="text-volt-muted">
              Recombining binomial lattice over N discrete steps (Δt = T / N) with backward
              induction and node-wise early exercise maximization for American contracts:
            </p>
            <pre className="mt-2 overflow-x-auto rounded bg-volt-panel p-2.5 font-mono text-[11px] text-emerald-300">
{`u = exp(σ√Δt),  d = 1 / u
p = (exp((r - q)Δt) - d) / (u - d)
V_node = max(Intrinsic, exp(-rΔt)·[p·V_up + (1-p)·V_down])`}
            </pre>
            <p className="mt-2 text-[11px] text-slate-400">
              Validates risk-neutral probability p ∈ [0, 1]. European CRR converges toward BSM as
              N increases, while American values capture early exercise premia.
            </p>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">3. Greeks &amp; Units Conventions</h3>
              <Badge variant="neutral">Analytical + FD</Badge>
            </div>
            <ul className="space-y-1 text-volt-muted">
              <li>• <strong className="text-volt-text">Delta:</strong> ∂V/∂S (per $1 spot move).</li>
              <li>• <strong className="text-volt-text">Gamma:</strong> ∂²V/∂S² (Delta change per $1 spot).</li>
              <li>• <strong className="text-volt-text">Vega:</strong> reported per +1 percentage-point (+0.01) vol change.</li>
              <li>• <strong className="text-volt-text">Theta:</strong> reported daily (annualized / 365) and annualized.</li>
              <li>• <strong className="text-volt-text">Rho:</strong> reported per +1 percentage-point (+0.01) rate change.</li>
            </ul>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">4. Implied Vol &amp; Realized Vol</h3>
              <Badge variant="warning">Numerical</Badge>
            </div>
            <ul className="space-y-1 text-volt-muted">
              <li>• <strong className="text-volt-text">IV Solver:</strong> Checks European no-arbitrage bounds before running bracket-safeguarded Newton-Raphson with Brent&apos;s method fallback.</li>
              <li>• <strong className="text-volt-text">Historical Vol:</strong> Uses daily log returns r_t = ln(P_t / P_&#123;t-1&#125;) and HV = std(r) × √(annualization_factor), defaulting to sample std (ddof=1).</li>
              <li>• <strong className="text-volt-text">Phase 1 Scope Limitations:</strong> Constant-volatility European BSM assumptions; no live exchange feeds.</li>
            </ul>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">5. Raw SVI &amp; Surface Arbitrage</h3>
              <Badge variant="accent">Phase 2</Badge>
            </div>
            <p className="text-volt-muted">
              Calibrates raw SVI total variance w(k) = a + b·(ρ(k - m) + √((k - m)² + σ²)) against
              log-forward moneyness k = ln(K/F) and explicitly checks Gatheral&apos;s butterfly
              condition g(k) ≥ 0 and cross-maturity calendar monotonicity w(k, T₂) ≥ w(k, T₁).
            </p>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">6. Monte Carlo, LSMC &amp; Crank-Nicolson PDE</h3>
              <Badge variant="success">Phase 2</Badge>
            </div>
            <ul className="space-y-1 text-volt-muted">
              <li>• <strong className="text-volt-text">Monte Carlo:</strong> Standard, Antithetic (+Z, -Z), and Control Variate (X = e^(-rT)S_T) estimators with measured variance reduction ratios.</li>
              <li>• <strong className="text-volt-text">Longstaff-Schwartz:</strong> Backward least-squares continuation regression (Laguerre or Polynomial basis) on ITM paths.</li>
              <li>• <strong className="text-volt-text">Crank-Nicolson PDE:</strong> Rannacher startup + tridiagonal solve (and PSOR free-boundary constraint for American exercise).</li>
            </ul>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs md:col-span-2">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">7. Portfolio Risk, VaR &amp; Rolling Backtesting Conventions</h3>
              <Badge variant="warning">Risk</Badge>
            </div>
            <p className="text-volt-muted">
              Loss-positive sign convention (L = -ΔV). Parametric VaR/ES uses Delta-Normal covariance scaling (√h) and ignores Gamma convexity; Historical Simulation and Monte Carlo VaR perform full nonlinear BSM repricing across empirical or correlated Cholesky risk-factor draws. Look-ahead-free rolling backtesting predicts day t VaR_t / ES_t strictly from [t - W, t - 1] and evaluates Kupiec (1995) LR_uc, Christoffersen (1998) LR_ind / LR_cc, and Acerbi-Szekely ES Z2 tail diagnostics.
            </p>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">8. Joint Power-Law SSVI Surface</h3>
              <Badge variant="accent">Phase 3</Badge>
            </div>
            <p className="text-volt-muted">
              Joint cross-maturity surface w(k, θ_T) = (θ_T / 2)[1 + ρ φ(θ_T)k + √((φ(θ_T)k + ρ)² + 1 - ρ²)] with monotone ATM variance θ_T and Gatheral-Jacquier Theorem 4.2 sufficient butterfly bounds separated from post-calibration numerical g(k) checks.
            </p>
          </div>

          <div className="rounded border border-volt-border bg-volt-bg/70 p-3.5 text-xs">
            <div className="mb-1.5 flex items-center justify-between">
              <h3 className="font-semibold text-volt-text">9. Heston Stochastic Volatility</h3>
              <Badge variant="success">Phase 3</Badge>
            </div>
            <p className="text-volt-muted">
              Semi-analytical characteristic function using Albrecher et al. (2007) Little Heston Trap formulation (branch-cut stable) cross-checked against Antithetic Full-Truncation Euler Monte Carlo and Feller condition diagnostics (2κθ &gt; ξ²).
            </p>
          </div>
        </div>
      </Panel>
    </div>
  );
}
