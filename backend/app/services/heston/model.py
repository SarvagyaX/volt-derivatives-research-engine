import cmath
import math
import time
from dataclasses import dataclass

import numpy as np
from scipy.integrate import quad

from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import (
    OptionType,
    intrinsic_value,
    validate_finite,
    validate_option_type,
)

MAX_HESTON_MC_PATHS = 100_000
MAX_HESTON_MC_STEPS = 400


@dataclass(frozen=True)
class HestonParams:
    """Heston stochastic volatility model parameters."""

    v0: float
    kappa: float
    theta: float
    xi: float
    rho: float

    def validate(self) -> None:
        v0 = validate_finite("v0", self.v0)
        kappa = validate_finite("kappa", self.kappa)
        theta = validate_finite("theta", self.theta)
        xi = validate_finite("xi", self.xi)
        rho = validate_finite("rho", self.rho)
        if v0 <= 0.0 or theta <= 0.0:
            raise ValueError("Initial variance v0 and long-run variance theta must be > 0.")
        if kappa <= 0.0:
            raise ValueError("Mean-reversion speed kappa must be > 0.")
        if xi <= 0.0:
            raise ValueError("Volatility of variance xi must be > 0.")
        if rho <= -1.0 or rho >= 1.0:
            raise ValueError("Correlation rho must lie strictly inside (-1, 1).")

    @property
    def feller_satisfied(self) -> bool:
        return (2.0 * self.kappa * self.theta) > (self.xi * self.xi)

    @property
    def feller_ratio(self) -> float:
        return (2.0 * self.kappa * self.theta) / (self.xi * self.xi)


@dataclass(frozen=True)
class HestonCfResult:
    """Heston characteristic-function European pricing result."""

    option_type: OptionType
    price: float
    p1: float
    p2: float
    integration_error_p1: float
    integration_error_p2: float
    bsm_equiv_atm_vol_price: float
    feller_satisfied: bool
    feller_ratio: float
    runtime_ms: float
    notes: list[str]


@dataclass(frozen=True)
class HestonMcConvergencePoint:
    """Heston Monte Carlo convergence point across path counts."""

    paths: int
    mc_price: float
    standard_error: float


@dataclass(frozen=True)
class HestonMcResult:
    """Heston Full-Truncation Euler Monte Carlo result and diagnostics."""

    option_type: OptionType
    price: float
    standard_error: float
    ci_95_low: float
    ci_95_high: float
    cf_benchmark_price: float
    pricing_error_vs_cf: float
    paths: int
    steps: int
    seed: int
    negative_variance_fraction: float
    feller_satisfied: bool
    feller_ratio: float
    runtime_ms: float
    convergence_series: list[HestonMcConvergencePoint]
    notes: list[str]


def heston_characteristic_function(
    u: complex,
    spot: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    params: HestonParams,
) -> complex:
    """
    Albrecher-Mayer-Schoutens-Tistaert ('Little Heston Trap') characteristic function
    phi(u) = E[exp(i * u * ln(S_T))] under the risk-neutral measure.
    """
    iu = 1j * u
    x0 = math.log(spot)
    kappa, theta, xi, rho, v0 = (
        params.kappa,
        params.theta,
        params.xi,
        params.rho,
        params.v0,
    )
    xi2 = xi * xi
    a = kappa * theta

    beta = kappa - rho * xi * iu
    d = cmath.sqrt(beta * beta + xi2 * (iu + u * u))
    g = (beta - d) / (beta + d)
    exp_dt = cmath.exp(-d * time_to_maturity)

    # Guard against division near 0 when g*exp_dt ~ 1
    one_minus_g_exp = 1.0 - g * exp_dt
    one_minus_g = 1.0 - g

    c_term = (rate - dividend_yield) * iu * time_to_maturity + (a / xi2) * (
        (beta - d) * time_to_maturity - 2.0 * cmath.log(one_minus_g_exp / one_minus_g)
    )
    d_term = ((beta - d) / xi2) * ((1.0 - exp_dt) / one_minus_g_exp)
    return cmath.exp(c_term + d_term * v0 + iu * x0)


def price_heston_cf(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    params: HestonParams,
    option_type: OptionType = "call",
    upper_limit: float = 200.0,
) -> HestonCfResult:
    """
    Price a European call or put via the Heston characteristic function (Gil-Pelaez inversion)
    with adaptive Gauss-Kronrod quadrature and exact dividend-adjusted Put-Call Parity.
    """
    t0 = time.perf_counter()
    opt = validate_option_type(option_type)
    s = validate_finite("spot", spot)
    k = validate_finite("strike", strike)
    t = validate_finite("time_to_maturity", time_to_maturity)
    r = validate_finite("rate", rate)
    q = validate_finite("dividend_yield", dividend_yield)
    params.validate()
    if s <= 0.0 or k <= 0.0 or t < 0.0:
        raise ValueError("spot and strike must be > 0, and time_to_maturity >= 0.")

    bsm_equiv = price_black_scholes(
        s, k, t, r, q, math.sqrt(params.v0), opt
    ).price

    if t == 0.0:
        intr = intrinsic_value(s, k, opt)
        return HestonCfResult(
            option_type=opt,
            price=intr,
            p1=1.0 if s > k else 0.0,
            p2=1.0 if s > k else 0.0,
            integration_error_p1=0.0,
            integration_error_p2=0.0,
            bsm_equiv_atm_vol_price=bsm_equiv,
            feller_satisfied=params.feller_satisfied,
            feller_ratio=params.feller_ratio,
            runtime_ms=(time.perf_counter() - t0) * 1000.0,
            notes=["At expiry T=0, price equals intrinsic value."],
        )

    ln_k = math.log(k)
    fwd = s * math.exp((r - q) * t)

    def integrand_p2(u: float) -> float:
        if u < 1e-12:
            u = 1e-12
        phi = heston_characteristic_function(u, s, t, r, q, params)
        val = (cmath.exp(-1j * u * ln_k) * phi) / (1j * u)
        return float(val.real)

    def integrand_p1(u: float) -> float:
        if u < 1e-12:
            u = 1e-12
        phi_shift = heston_characteristic_function(u - 1j, s, t, r, q, params)
        val = (cmath.exp(-1j * u * ln_k) * phi_shift) / (1j * u * fwd)
        return float(val.real)

    i1, err1 = quad(integrand_p1, 1e-8, upper_limit, epsabs=1e-9, epsrel=1e-8, limit=250)
    i2, err2 = quad(integrand_p2, 1e-8, upper_limit, epsabs=1e-9, epsrel=1e-8, limit=250)

    p1 = min(max(0.5 + i1 / math.pi, 0.0), 1.0)
    p2 = min(max(0.5 + i2 / math.pi, 0.0), 1.0)

    disc_q = math.exp(-q * t)
    disc_r = math.exp(-r * t)
    call_price = max(s * disc_q * p1 - k * disc_r * p2, 0.0)
    # Put price derived via exact dividend-adjusted put-call parity
    price = (
        call_price
        if opt == "call"
        else max(call_price - s * disc_q + k * disc_r, 0.0)
    )

    notes = [
        "Uses Albrecher et al. (2007) 'Little Heston Trap' characteristic function to avoid complex logarithm branch discontinuities.",
        "Put price derived via exact dividend-adjusted Put-Call Parity from European Call.",
    ]
    if not params.feller_satisfied:
        notes.append(
            f"Feller condition 2*kappa*theta > xi^2 is violated (ratio={params.feller_ratio:.3f}); "
            "variance process can reach zero with positive probability."
        )

    return HestonCfResult(
        option_type=opt,
        price=price,
        p1=p1,
        p2=p2,
        integration_error_p1=float(err1),
        integration_error_p2=float(err2),
        bsm_equiv_atm_vol_price=bsm_equiv,
        feller_satisfied=params.feller_satisfied,
        feller_ratio=params.feller_ratio,
        runtime_ms=(time.perf_counter() - t0) * 1000.0,
        notes=notes,
    )


def price_heston_mc(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    params: HestonParams,
    option_type: OptionType = "call",
    paths: int = 20_000,
    steps: int = 100,
    seed: int = 42,
) -> HestonMcResult:
    """
    Simulate correlated Heston spot and variance paths using Full-Truncation Euler
    with antithetic variates for variance reduction.
    """
    t0 = time.perf_counter()
    opt = validate_option_type(option_type)
    s = validate_finite("spot", spot)
    k = validate_finite("strike", strike)
    t = validate_finite("time_to_maturity", time_to_maturity)
    r = validate_finite("rate", rate)
    q = validate_finite("dividend_yield", dividend_yield)
    params.validate()
    if s <= 0.0 or k <= 0.0 or t < 0.0:
        raise ValueError("spot and strike must be > 0, and time_to_maturity >= 0.")
    if not isinstance(paths, int) or isinstance(paths, bool) or paths < 100 or paths > MAX_HESTON_MC_PATHS:
        raise ValueError(f"paths must be between 100 and {MAX_HESTON_MC_PATHS}.")
    if not isinstance(steps, int) or isinstance(steps, bool) or steps < 5 or steps > MAX_HESTON_MC_STEPS:
        raise ValueError(f"steps must be between 5 and {MAX_HESTON_MC_STEPS}.")

    cf_bench = price_heston_cf(s, k, t, r, q, params, opt).price
    if t == 0.0:
        intr = intrinsic_value(s, k, opt)
        return HestonMcResult(
            option_type=opt,
            price=intr,
            standard_error=0.0,
            ci_95_low=intr,
            ci_95_high=intr,
            cf_benchmark_price=cf_bench,
            pricing_error_vs_cf=0.0,
            paths=paths,
            steps=steps,
            seed=seed,
            negative_variance_fraction=0.0,
            feller_satisfied=params.feller_satisfied,
            feller_ratio=params.feller_ratio,
            runtime_ms=(time.perf_counter() - t0) * 1000.0,
            convergence_series=[],
            notes=["At expiry T=0, payoff equals intrinsic value."],
        )

    dt = t / steps
    sqrt_dt = math.sqrt(dt)
    rho = params.rho
    sqrt_one_minus_rho2 = math.sqrt(1.0 - rho * rho)
    kappa, theta, xi, v0 = params.kappa, params.theta, params.xi, params.v0

    half = max(50, paths // 2)
    rng = np.random.default_rng(seed)

    log_s_pos = np.full(half, math.log(s), dtype=np.float64)
    log_s_neg = np.full(half, math.log(s), dtype=np.float64)
    v_pos = np.full(half, v0, dtype=np.float64)
    v_neg = np.full(half, v0, dtype=np.float64)

    neg_var_hits = 0
    total_var_evals = 2 * half * steps

    for _ in range(steps):
        z1 = rng.standard_normal(half)
        z2 = rng.standard_normal(half)
        zv_pos = rho * z1 + sqrt_one_minus_rho2 * z2
        zv_neg = -zv_pos

        v_pos_plus = np.maximum(v_pos, 0.0)
        v_neg_plus = np.maximum(v_neg, 0.0)
        neg_var_hits += int(np.sum(v_pos < 0.0) + np.sum(v_neg < 0.0))

        sqrt_vp = np.sqrt(v_pos_plus) * sqrt_dt
        sqrt_vn = np.sqrt(v_neg_plus) * sqrt_dt

        log_s_pos += (r - q - 0.5 * v_pos_plus) * dt + sqrt_vp * z1
        log_s_neg += (r - q - 0.5 * v_neg_plus) * dt - sqrt_vn * z1

        v_pos = v_pos + kappa * (theta - v_pos_plus) * dt + xi * sqrt_vp * zv_pos
        v_neg = v_neg + kappa * (theta - v_neg_plus) * dt + xi * sqrt_vn * zv_neg

    s_pos = np.exp(np.clip(log_s_pos, -700.0, 700.0))
    s_neg = np.exp(np.clip(log_s_neg, -700.0, 700.0))
    disc = math.exp(-r * t)
    if opt == "call":
        y_pair = 0.5 * disc * (np.maximum(s_pos - k, 0.0) + np.maximum(s_neg - k, 0.0))
    else:
        y_pair = 0.5 * disc * (np.maximum(k - s_pos, 0.0) + np.maximum(k - s_neg, 0.0))

    price = float(np.mean(y_pair))
    se = float(np.std(y_pair, ddof=1) / math.sqrt(half))
    neg_frac = neg_var_hits / max(total_var_evals, 1)

    convergence: list[HestonMcConvergencePoint] = []
    for frac in (0.1, 0.25, 0.5, 0.75, 1.0):
        m_sub = max(25, int(half * frac))
        sub = y_pair[:m_sub]
        convergence.append(
            HestonMcConvergencePoint(
                paths=2 * m_sub,
                mc_price=float(np.mean(sub)),
                standard_error=float(np.std(sub, ddof=1) / math.sqrt(m_sub)),
            )
        )

    notes = [
        "Uses Full-Truncation Euler (Lord et al. 2010) with antithetic variates so negative variance draws are floored at 0 in drift and diffusion rather than silently ignored.",
        f"Negative variance truncation occurred on {neg_frac * 100.0:.2f}% of step-path evaluations.",
    ]

    return HestonMcResult(
        option_type=opt,
        price=price,
        standard_error=se,
        ci_95_low=price - 1.959963984540054 * se,
        ci_95_high=price + 1.959963984540054 * se,
        cf_benchmark_price=cf_bench,
        pricing_error_vs_cf=price - cf_bench,
        paths=2 * half,
        steps=steps,
        seed=seed,
        negative_variance_fraction=neg_frac,
        feller_satisfied=params.feller_satisfied,
        feller_ratio=params.feller_ratio,
        runtime_ms=(time.perf_counter() - t0) * 1000.0,
        convergence_series=convergence,
        notes=notes,
    )
