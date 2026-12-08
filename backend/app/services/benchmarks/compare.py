import time
from dataclasses import dataclass

from app.services.american.longstaff_schwartz import price_american_longstaff_schwartz
from app.services.heston.model import HestonParams, price_heston_cf, price_heston_mc
from app.services.monte_carlo.pricer import price_monte_carlo_european
from app.services.pde.crank_nicolson import price_pde_crank_nicolson
from app.services.pricing.binomial import price_binomial_crr
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import OptionType, validate_contract_inputs, validate_option_type


@dataclass(frozen=True)
class ModelBenchmarkRow:
    """Single comparable pricing solver output inside a cross-model benchmark."""

    model_id: str
    model_name: str
    regime: str
    exercise_style: str
    reference_model: str
    price: float
    abs_diff_vs_reference: float
    rel_diff_pct: float | None
    numerical_error_estimate: float | None
    runtime_ms: float
    convergence_status: str
    assumptions: str


@dataclass(frozen=True)
class CrossModelBenchmarkResult:
    """Unified comparison across constant-volatility and Heston stochastic-volatility engines."""

    option_type: OptionType
    bsm_european_price: float
    crr_american_price: float
    heston_cf_price: float
    rows: list[ModelBenchmarkRow]
    compatibility_notes: list[str]


def run_cross_model_benchmark(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "put",
    crr_steps: int = 300,
    mc_paths: int = 20_000,
    mc_steps: int = 50,
    pde_spot_steps: int = 160,
    pde_time_steps: int = 160,
    heston_kappa: float = 2.0,
    heston_theta: float | None = None,
    heston_xi: float = 0.35,
    heston_rho: float = -0.60,
    seed: int = 42,
) -> CrossModelBenchmarkResult:
    """
    Execute BSM, CRR, Monte Carlo, LSMC, Crank-Nicolson PDE, Heston CF, and Heston MC
    on matching contract terms, reporting measured runtimes and regime-appropriate differences.
    """
    opt = validate_option_type(option_type)
    s, k, t, r, q, sigma = validate_contract_inputs(
        spot, strike, time_to_maturity, rate, dividend_yield, volatility
    )
    v0 = max(sigma * sigma, 1e-4)
    theta_val = heston_theta if heston_theta is not None else v0
    h_params = HestonParams(
        v0=v0, kappa=heston_kappa, theta=theta_val, xi=heston_xi, rho=heston_rho
    )
    h_params.validate()

    rows: list[ModelBenchmarkRow] = []

    def rel_pct(diff: float, ref: float) -> float | None:
        return (abs(diff) / ref * 100.0) if abs(ref) > 1e-12 else None

    # 1. BSM European (Reference for European constant-vol)
    t0 = time.perf_counter()
    bsm = price_black_scholes(s, k, t, r, q, sigma, opt)
    bsm_ms = (time.perf_counter() - t0) * 1000.0
    rows.append(
        ModelBenchmarkRow(
            model_id="bsm_european",
            model_name="Black-Scholes-Merton",
            regime="Constant Volatility",
            exercise_style="european",
            reference_model="Self (Closed-Form Benchmark)",
            price=bsm.price,
            abs_diff_vs_reference=0.0,
            rel_diff_pct=0.0,
            numerical_error_estimate=0.0,
            runtime_ms=bsm_ms,
            convergence_status="exact_closed_form",
            assumptions="Continuous trading, constant r, q, sigma; European exercise.",
        )
    )

    # 2. CRR Binomial (European)
    t0 = time.perf_counter()
    crr_eu = price_binomial_crr(s, k, t, r, q, sigma, opt, "european", crr_steps)
    crr_eu_ms = (time.perf_counter() - t0) * 1000.0
    diff_crr_eu = crr_eu.price - bsm.price
    rows.append(
        ModelBenchmarkRow(
            model_id="crr_european",
            model_name=f"CRR Binomial (N={crr_steps})",
            regime="Constant Volatility",
            exercise_style="european",
            reference_model="BSM European",
            price=crr_eu.price,
            abs_diff_vs_reference=diff_crr_eu,
            rel_diff_pct=rel_pct(diff_crr_eu, bsm.price),
            numerical_error_estimate=abs(diff_crr_eu),
            runtime_ms=crr_eu_ms,
            convergence_status="converged",
            assumptions=f"Discrete {crr_steps}-step CRR recombining lattice; converges to BSM.",
        )
    )

    # 3. Monte Carlo Control Variate (European)
    t0 = time.perf_counter()
    mc = price_monte_carlo_european(s, k, t, r, q, sigma, opt, mc_paths, mc_steps, seed)
    mc_ms = (time.perf_counter() - t0) * 1000.0
    diff_mc = mc.control_variate.price - bsm.price
    rows.append(
        ModelBenchmarkRow(
            model_id="mc_control_variate",
            model_name=f"Monte Carlo CV ({mc_paths:,} paths)",
            regime="Constant Volatility",
            exercise_style="european",
            reference_model="BSM European",
            price=mc.control_variate.price,
            abs_diff_vs_reference=diff_mc,
            rel_diff_pct=rel_pct(diff_mc, bsm.price),
            numerical_error_estimate=mc.control_variate.standard_error,
            runtime_ms=mc_ms,
            convergence_status="converged" if abs(diff_mc) <= 3.5 * max(mc.control_variate.standard_error, 1e-9) else "sampling_noise",
            assumptions=f"GBM log-Euler simulation (seed={seed}) with S_T control variate.",
        )
    )

    # 4. Crank-Nicolson PDE (European)
    t0 = time.perf_counter()
    pde_eu = price_pde_crank_nicolson(
        s, k, t, r, q, sigma, opt, "european", pde_spot_steps, pde_time_steps
    )
    pde_eu_ms = (time.perf_counter() - t0) * 1000.0
    diff_pde_eu = pde_eu.price - bsm.price
    rows.append(
        ModelBenchmarkRow(
            model_id="pde_european",
            model_name=f"Crank-Nicolson PDE ({pde_spot_steps}x{pde_time_steps})",
            regime="Constant Volatility",
            exercise_style="european",
            reference_model="BSM European",
            price=pde_eu.price,
            abs_diff_vs_reference=diff_pde_eu,
            rel_diff_pct=rel_pct(diff_pde_eu, bsm.price),
            numerical_error_estimate=abs(diff_pde_eu),
            runtime_ms=pde_eu_ms,
            convergence_status="converged",
            assumptions="Rannacher-smoothed Crank-Nicolson with truncated Dirichlet boundaries.",
        )
    )

    # 5. CRR Binomial (American Benchmark)
    t0 = time.perf_counter()
    crr_am = price_binomial_crr(s, k, t, r, q, sigma, opt, "american", crr_steps)
    crr_am_ms = (time.perf_counter() - t0) * 1000.0
    rows.append(
        ModelBenchmarkRow(
            model_id="crr_american",
            model_name=f"CRR Binomial American (N={crr_steps})",
            regime="Constant Volatility",
            exercise_style="american",
            reference_model="Self (American Lattice Benchmark)",
            price=crr_am.price,
            abs_diff_vs_reference=0.0,
            rel_diff_pct=0.0,
            numerical_error_estimate=None,
            runtime_ms=crr_am_ms,
            convergence_status="converged",
            assumptions="Discrete early-exercise backward induction on CRR lattice.",
        )
    )

    # 6. Longstaff-Schwartz American MC
    lsmc_paths = min(mc_paths, 50_000)
    t0 = time.perf_counter()
    lsmc = price_american_longstaff_schwartz(
        s, k, t, r, q, sigma, opt, lsmc_paths, min(mc_steps, 100), "laguerre", 3, True, seed
    )
    lsmc_ms = (time.perf_counter() - t0) * 1000.0
    diff_lsmc = lsmc.price - crr_am.price
    rows.append(
        ModelBenchmarkRow(
            model_id="lsmc_american",
            model_name=f"Longstaff-Schwartz ({lsmc_paths:,} paths)",
            regime="Constant Volatility",
            exercise_style="american",
            reference_model="CRR American",
            price=lsmc.price,
            abs_diff_vs_reference=diff_lsmc,
            rel_diff_pct=rel_pct(diff_lsmc, crr_am.price),
            numerical_error_estimate=lsmc.standard_error,
            runtime_ms=lsmc_ms,
            convergence_status="converged" if abs(diff_lsmc) <= max(0.35, 3.5 * lsmc.standard_error) else "basis_bias_or_noise",
            assumptions="Laguerre (deg=3) regression on ITM paths; finite basis introduces slight low bias.",
        )
    )

    # 7. Crank-Nicolson PDE (American PSOR)
    t0 = time.perf_counter()
    pde_am = price_pde_crank_nicolson(
        s, k, t, r, q, sigma, opt, "american", pde_spot_steps, pde_time_steps
    )
    pde_am_ms = (time.perf_counter() - t0) * 1000.0
    diff_pde_am = pde_am.price - crr_am.price
    rows.append(
        ModelBenchmarkRow(
            model_id="pde_american",
            model_name=f"Crank-Nicolson PSOR ({pde_spot_steps}x{pde_time_steps})",
            regime="Constant Volatility",
            exercise_style="american",
            reference_model="CRR American",
            price=pde_am.price,
            abs_diff_vs_reference=diff_pde_am,
            rel_diff_pct=rel_pct(diff_pde_am, crr_am.price),
            numerical_error_estimate=abs(diff_pde_am),
            runtime_ms=pde_am_ms,
            convergence_status="converged",
            assumptions="Rannacher Crank-Nicolson + PSOR early-exercise free-boundary projection.",
        )
    )

    # 8. Heston Characteristic Function (Reference for Stochastic Vol)
    h_cf = price_heston_cf(s, k, t, r, q, h_params, opt)
    rows.append(
        ModelBenchmarkRow(
            model_id="heston_cf",
            model_name="Heston Characteristic Function",
            regime="Stochastic Volatility",
            exercise_style="european",
            reference_model="Self (Stochastic-Vol CF Benchmark)",
            price=h_cf.price,
            abs_diff_vs_reference=0.0,
            rel_diff_pct=0.0,
            numerical_error_estimate=max(h_cf.integration_error_p1, h_cf.integration_error_p2),
            runtime_ms=h_cf.runtime_ms,
            convergence_status="converged",
            assumptions=f"Stochastic variance (v0={v0:.4f}, kappa={heston_kappa}, theta={theta_val:.4f}, xi={heston_xi}, rho={heston_rho}).",
        )
    )

    # 9. Heston Monte Carlo (Full Truncation Euler)
    h_mc_paths = min(mc_paths, 40_000)
    h_mc = price_heston_mc(
        s, k, t, r, q, h_params, opt, paths=h_mc_paths, steps=max(mc_steps, 80), seed=seed
    )
    diff_hmc = h_mc.price - h_cf.price
    rows.append(
        ModelBenchmarkRow(
            model_id="heston_mc",
            model_name=f"Heston Monte Carlo ({h_mc_paths:,} paths)",
            regime="Stochastic Volatility",
            exercise_style="european",
            reference_model="Heston CF",
            price=h_mc.price,
            abs_diff_vs_reference=diff_hmc,
            rel_diff_pct=rel_pct(diff_hmc, h_cf.price),
            numerical_error_estimate=h_mc.standard_error,
            runtime_ms=h_mc.runtime_ms,
            convergence_status="converged" if abs(diff_hmc) <= max(0.15, 3.5 * h_mc.standard_error) else "discretization_or_noise",
            assumptions="Full-Truncation Euler with antithetic variates; matched to Heston CF.",
        )
    )

    compatibility_notes = [
        "European constant-volatility solvers (CRR European, MC CV, PDE European) are benchmarked directly against BSM European.",
        "American constant-volatility solvers (LSMC, PDE PSOR) are benchmarked against CRR American; they differ from European prices whenever early exercise is optimal.",
        "Heston Characteristic Function and Heston MC assume stochastic mean-reverting variance (xi > 0, rho != 0) and should NOT be expected to equal constant-volatility BSM except as xi -> 0 and v0 = theta.",
    ]

    return CrossModelBenchmarkResult(
        option_type=opt,
        bsm_european_price=bsm.price,
        crr_american_price=crr_am.price,
        heston_cf_price=h_cf.price,
        rows=rows,
        compatibility_notes=compatibility_notes,
    )
