import math
from dataclasses import dataclass

import numpy as np

from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import (
    OptionType,
    intrinsic_value,
    validate_contract_inputs,
    validate_option_type,
)

MAX_MC_PATHS = 200_000
MAX_MC_STEPS = 500


@dataclass(frozen=True)
class EstimatorStats:
    """Pricing estimate and precision diagnostics for one Monte Carlo estimator."""

    method: str
    price: float
    standard_error: float
    ci_95_low: float
    ci_95_high: float
    pricing_error_vs_bsm: float
    variance_reduction_ratio: float
    variance_reduction_improved: bool


@dataclass(frozen=True)
class McConvergencePoint:
    """Single sample-size point on Monte Carlo convergence profile."""

    paths: int
    standard_price: float
    antithetic_price: float
    control_variate_price: float
    standard_se: float
    antithetic_se: float
    control_variate_se: float


@dataclass(frozen=True)
class HistogramBin:
    """Terminal asset price distribution bin."""

    bin_center: float
    count: int


@dataclass(frozen=True)
class MonteCarloResult:
    """Complete European GBM Monte Carlo pricing and variance-reduction comparison."""

    option_type: OptionType
    paths: int
    steps: int
    seed: int
    bsm_benchmark: float
    standard: EstimatorStats
    antithetic: EstimatorStats
    control_variate: EstimatorStats
    control_variate_beta: float
    convergence_series: list[McConvergencePoint]
    terminal_spot_histogram: list[HistogramBin]
    notes: list[str]


def _simulate_terminal_spots(
    spot: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    n_paths: int,
    steps: int,
    rng: np.random.Generator,
    antithetic: bool = False,
) -> tuple[np.ndarray, np.ndarray | None]:
    """
    Simulate risk-neutral GBM terminal spot prices.

    Returns (s_t_primary, s_t_antithetic_or_none).
    """
    dt = time_to_maturity / steps
    drift = (rate - dividend_yield - 0.5 * volatility * volatility) * dt
    vol_dt = volatility * math.sqrt(dt)

    if antithetic:
        half = max(1, n_paths // 2)
        z = rng.standard_normal((half, steps))
        log_inc = drift + vol_dt * z
        log_inc_anti = drift - vol_dt * z
        s_pos = spot * np.exp(np.sum(log_inc, axis=1))
        s_neg = spot * np.exp(np.sum(log_inc_anti, axis=1))
        return s_pos, s_neg

    z = rng.standard_normal((n_paths, steps))
    log_inc = drift + vol_dt * z
    s_t = spot * np.exp(np.sum(log_inc, axis=1))
    return s_t, None


def _payoff_vec(spots: np.ndarray, strike: float, option_type: OptionType, disc: float) -> np.ndarray:
    if option_type == "call":
        return disc * np.maximum(spots - strike, 0.0)
    return disc * np.maximum(strike - spots, 0.0)


def price_monte_carlo_european(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "call",
    paths: int = 20_000,
    steps: int = 50,
    seed: int = 42,
) -> MonteCarloResult:
    """
    Price a European option via vectorized GBM Monte Carlo using Standard, Antithetic,
    and Control-Variate (discounted spot) estimators.
    """
    opt = validate_option_type(option_type)
    s, k, t, r, q, sigma = validate_contract_inputs(spot, strike, time_to_maturity, rate, dividend_yield, volatility)
    if not isinstance(paths, int) or isinstance(paths, bool) or paths < 100 or paths > MAX_MC_PATHS:
        raise ValueError(f"paths must be an integer between 100 and {MAX_MC_PATHS} (got {paths}).")
    if not isinstance(steps, int) or isinstance(steps, bool) or steps < 1 or steps > MAX_MC_STEPS:
        raise ValueError(f"steps must be an integer between 1 and {MAX_MC_STEPS} (got {steps}).")

    bsm = price_black_scholes(s, k, t, r, q, sigma, opt).price

    if t == 0.0 or sigma == 0.0:
        det_val = bsm if t > 0.0 else intrinsic_value(s, k, opt)
        est = EstimatorStats(
            method="deterministic",
            price=det_val,
            standard_error=0.0,
            ci_95_low=det_val,
            ci_95_high=det_val,
            pricing_error_vs_bsm=0.0,
            variance_reduction_ratio=1.0,
            variance_reduction_improved=False,
        )
        return MonteCarloResult(
            option_type=opt,
            paths=paths,
            steps=steps,
            seed=seed,
            bsm_benchmark=bsm,
            standard=est,
            antithetic=est,
            control_variate=est,
            control_variate_beta=0.0,
            convergence_series=[],
            terminal_spot_histogram=[HistogramBin(bin_center=s, count=paths)],
            notes=["Zero-maturity or zero-volatility boundary evaluated deterministically."],
        )

    disc = math.exp(-r * t)
    rng_std = np.random.default_rng(seed)
    s_t_std, _ = _simulate_terminal_spots(s, t, r, q, sigma, paths, steps, rng_std, antithetic=False)
    y_std = _payoff_vec(s_t_std, k, opt, disc)

    mean_std = float(np.mean(y_std))
    se_std = float(np.std(y_std, ddof=1) / math.sqrt(len(y_std)))

    # Antithetic estimator with equal total path evaluations (paths//2 pairs)
    rng_anti = np.random.default_rng(seed + 10_007)
    s_pos, s_neg = _simulate_terminal_spots(s, t, r, q, sigma, paths, steps, rng_anti, antithetic=True)
    assert s_neg is not None
    y_pair = 0.5 * (_payoff_vec(s_pos, k, opt, disc) + _payoff_vec(s_neg, k, opt, disc))
    mean_anti = float(np.mean(y_pair))
    se_anti = float(np.std(y_pair, ddof=1) / math.sqrt(len(y_pair)))

    # Control variate using X = exp(-rT) * S_T whose exact expectation is S * exp(-qT)
    x_ctrl = disc * s_t_std
    expected_x = s * math.exp(-q * t)
    var_x = float(np.var(x_ctrl, ddof=1))
    if var_x > 1e-18:
        cov_yx = float(np.cov(y_std, x_ctrl, ddof=1)[0, 1])
        beta = cov_yx / var_x
    else:
        beta = 0.0
    y_cv = y_std - beta * (x_ctrl - expected_x)
    mean_cv = float(np.mean(y_cv))
    se_cv = float(np.std(y_cv, ddof=1) / math.sqrt(len(y_cv)))

    def make_stats(name: str, price_val: float, se_val: float) -> EstimatorStats:
        ratio = (se_std / se_val) ** 2 if se_val > 1e-16 else 1.0
        return EstimatorStats(
            method=name,
            price=price_val,
            standard_error=se_val,
            ci_95_low=price_val - 1.959963984540054 * se_val,
            ci_95_high=price_val + 1.959963984540054 * se_val,
            pricing_error_vs_bsm=price_val - bsm,
            variance_reduction_ratio=ratio,
            variance_reduction_improved=ratio > 1.0001,
        )

    std_stats = make_stats("standard", mean_std, se_std)
    anti_stats = make_stats("antithetic", mean_anti, se_anti)
    cv_stats = make_stats("control_variate", mean_cv, se_cv)

    # Convergence series across prefix slices of the simulated samples
    raw_grid = sorted({max(100, int(paths * f)) for f in (0.05, 0.1, 0.25, 0.5, 0.75, 1.0)})
    convergence: list[McConvergencePoint] = []
    for n_sub in raw_grid:
        if n_sub < 50:
            continue
        sub_std = y_std[:n_sub]
        sub_cv = y_cv[:n_sub]
        sub_pairs = y_pair[: max(25, n_sub // 2)]
        convergence.append(
            McConvergencePoint(
                paths=n_sub,
                standard_price=float(np.mean(sub_std)),
                antithetic_price=float(np.mean(sub_pairs)),
                control_variate_price=float(np.mean(sub_cv)),
                standard_se=float(np.std(sub_std, ddof=1) / math.sqrt(len(sub_std))),
                antithetic_se=float(np.std(sub_pairs, ddof=1) / math.sqrt(len(sub_pairs))),
                control_variate_se=float(np.std(sub_cv, ddof=1) / math.sqrt(len(sub_cv))),
            )
        )

    # Terminal spot histogram (25 bins)
    counts, edges = np.histogram(s_t_std, bins=25)
    histogram = [
        HistogramBin(bin_center=float(0.5 * (edges[i] + edges[i + 1])), count=int(counts[i]))
        for i in range(len(counts))
    ]

    notes = [
        "All estimators share constant-parameter risk-neutral GBM assumptions matching BSM.",
        "Antithetic variates pair (+Z, -Z) paths so SE reflects independent pair averages.",
        "Control variate uses X = exp(-rT)*S_T with exact analytical expectation S*exp(-qT).",
        "Variance reduction ratios are measured empirically from sample standard errors.",
    ]

    return MonteCarloResult(
        option_type=opt,
        paths=paths,
        steps=steps,
        seed=seed,
        bsm_benchmark=bsm,
        standard=std_stats,
        antithetic=anti_stats,
        control_variate=cv_stats,
        control_variate_beta=beta,
        convergence_series=convergence,
        terminal_spot_histogram=histogram,
        notes=notes,
    )
