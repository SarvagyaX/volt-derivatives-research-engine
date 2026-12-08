import math
from dataclasses import dataclass
from typing import Literal

import numpy as np

from app.services.pricing.binomial import price_binomial_crr
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import (
    OptionType,
    intrinsic_value,
    validate_contract_inputs,
    validate_option_type,
)

BasisType = Literal["laguerre", "polynomial"]
MAX_LSMC_PATHS = 100_000
MAX_LSMC_STEPS = 250


@dataclass(frozen=True)
class LsmcConvergencePoint:
    """LSMC valuation and standard error across increasing path counts."""

    paths: int
    lsmc_price: float
    standard_error: float


@dataclass(frozen=True)
class LongstaffSchwartzResult:
    """Longstaff-Schwartz American option Monte Carlo output and benchmarks."""

    option_type: OptionType
    price: float
    standard_error: float
    ci_95_low: float
    ci_95_high: float
    paths: int
    steps: int
    basis: BasisType
    degree: int
    antithetic: bool
    seed: int
    early_exercise_path_fraction: float
    exercised_at_t0: bool
    crr_american_benchmark: float
    bsm_european_benchmark: float
    early_exercise_premium_vs_bsm: float
    diff_vs_crr_american: float
    convergence_series: list[LsmcConvergencePoint]
    notes: list[str]


def _build_basis(x: np.ndarray, basis: BasisType, degree: int) -> np.ndarray:
    """Construct regression design matrix on normalized spot x = S / K."""
    cols = [np.ones_like(x)]
    if basis == "polynomial":
        for d in range(1, degree + 1):
            cols.append(np.power(x, d))
    else:
        # Weighted Laguerre polynomials L_0, L_1, L_2, L_3 scaled by exp(-x/2)
        w = np.exp(-0.5 * np.clip(x, 0.0, 20.0))
        if degree >= 1:
            cols.append(w * (1.0 - x))
        if degree >= 2:
            cols.append(w * (1.0 - 2.0 * x + 0.5 * x * x))
        if degree >= 3:
            cols.append(w * (1.0 - 3.0 * x + 1.5 * x * x - (x**3) / 6.0))
        if degree >= 4:
            cols.append(w * (1.0 - 4.0 * x + 3.0 * x * x - (2.0 / 3.0) * (x**3) + (x**4) / 24.0))
    return np.column_stack(cols)


def _run_lsmc_on_paths(
    spot_paths: np.ndarray,
    strike: float,
    dt: float,
    rate: float,
    option_type: OptionType,
    basis: BasisType,
    degree: int,
) -> tuple[float, float, float, bool]:
    """Run backward LSMC induction on simulated path matrix of shape (n_paths, steps + 1)."""
    n_paths, n_cols = spot_paths.shape
    steps = n_cols - 1
    disc = math.exp(-rate * dt)

    def payoff_fn(s_vec: np.ndarray) -> np.ndarray:
        return np.maximum(s_vec - strike, 0.0) if option_type == "call" else np.maximum(strike - s_vec, 0.0)

    cf = payoff_fn(spot_paths[:, -1])
    exercised_step = np.where(cf > 0.0, steps, -1)

    for t_idx in range(steps - 1, 0, -1):
        cf = cf * disc
        intr = payoff_fn(spot_paths[:, t_idx])
        itm = intr > 0.0
        if int(np.sum(itm)) >= degree + 2:
            x_norm = spot_paths[itm, t_idx] / strike
            design = _build_basis(x_norm, basis, degree)
            beta, *_ = np.linalg.lstsq(design, cf[itm], rcond=None)
            cont_est = design @ beta
            ex_local = intr[itm] >= cont_est
            itm_indices = np.flatnonzero(itm)
            ex_indices = itm_indices[ex_local]
            cf[ex_indices] = intr[ex_indices]
            exercised_step[ex_indices] = t_idx

    cf = cf * disc
    continuation_mean = float(np.mean(cf))
    se = float(np.std(cf, ddof=1) / math.sqrt(n_paths))
    immediate_0 = intrinsic_value(float(spot_paths[0, 0]), strike, option_type)

    if immediate_0 > continuation_mean:
        return immediate_0, 0.0, 1.0, True

    early_frac = float(np.mean((exercised_step >= 1) & (exercised_step < steps)))
    return continuation_mean, se, early_frac, False


def price_american_longstaff_schwartz(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "put",
    paths: int = 20_000,
    steps: int = 50,
    basis: BasisType = "laguerre",
    degree: int = 3,
    antithetic: bool = True,
    seed: int = 42,
) -> LongstaffSchwartzResult:
    """
    Price an American call or put option via the Longstaff-Schwartz Least Squares Monte Carlo method.
    """
    opt = validate_option_type(option_type)
    s, k, t, r, q, sigma = validate_contract_inputs(spot, strike, time_to_maturity, rate, dividend_yield, volatility)
    if not isinstance(paths, int) or isinstance(paths, bool) or paths < 200 or paths > MAX_LSMC_PATHS:
        raise ValueError(f"paths must be between 200 and {MAX_LSMC_PATHS} (got {paths}).")
    if not isinstance(steps, int) or isinstance(steps, bool) or steps < 5 or steps > MAX_LSMC_STEPS:
        raise ValueError(f"steps must be between 5 and {MAX_LSMC_STEPS} (got {steps}).")
    if basis not in ("laguerre", "polynomial"):
        raise ValueError(f"basis must be 'laguerre' or 'polynomial' (got {basis!r}).")
    if degree < 2 or degree > 4:
        raise ValueError(f"degree must be between 2 and 4 (got {degree}).")

    bsm_euro = price_black_scholes(s, k, t, r, q, sigma, opt).price
    crr_steps = min(max(steps * 4, 250), 1000)
    crr_amer = price_binomial_crr(s, k, t, r, q, sigma, opt, exercise_style="american", steps=crr_steps).price

    if t == 0.0 or sigma == 0.0:
        det_val = crr_amer if t > 0.0 else intrinsic_value(s, k, opt)
        return LongstaffSchwartzResult(
            option_type=opt,
            price=det_val,
            standard_error=0.0,
            ci_95_low=det_val,
            ci_95_high=det_val,
            paths=paths,
            steps=steps,
            basis=basis,
            degree=degree,
            antithetic=antithetic,
            seed=seed,
            early_exercise_path_fraction=0.0,
            exercised_at_t0=(det_val == intrinsic_value(s, k, opt) and det_val > bsm_euro),
            crr_american_benchmark=crr_amer,
            bsm_european_benchmark=bsm_euro,
            early_exercise_premium_vs_bsm=det_val - bsm_euro,
            diff_vs_crr_american=det_val - crr_amer,
            convergence_series=[],
            notes=["Zero-maturity or zero-volatility boundary evaluated deterministically."],
        )

    dt = t / steps
    drift = (r - q - 0.5 * sigma * sigma) * dt
    vol_dt = sigma * math.sqrt(dt)
    rng = np.random.default_rng(seed)

    if antithetic:
        half = paths // 2
        z_half = rng.standard_normal((half, steps))
        z = np.vstack([z_half, -z_half])
    else:
        z = rng.standard_normal((paths, steps))

    n_actual = z.shape[0]
    log_paths = np.zeros((n_actual, steps + 1), dtype=np.float64)
    log_paths[:, 0] = math.log(s)
    log_paths[:, 1:] = math.log(s) + np.cumsum(drift + vol_dt * z, axis=1)
    spot_paths = np.exp(np.clip(log_paths, -700.0, 700.0))

    price, se, early_frac, ex_t0 = _run_lsmc_on_paths(spot_paths, k, dt, r, opt, basis, degree)

    # Multi-path-count convergence series on slices (preserving antithetic pairing when enabled)
    frac_grid = [0.1, 0.25, 0.5, 0.75, 1.0]
    convergence: list[LsmcConvergencePoint] = []
    for f in frac_grid:
        n_sub = max(200, int(n_actual * f))
        if antithetic:
            half_sub = max(100, n_sub // 2)
            sub_paths = np.vstack([spot_paths[:half_sub], spot_paths[n_actual // 2 : n_actual // 2 + half_sub]])
        else:
            sub_paths = spot_paths[:n_sub]
        p_sub, se_sub, _, _ = _run_lsmc_on_paths(sub_paths, k, dt, r, opt, basis, degree)
        convergence.append(
            LsmcConvergencePoint(
                paths=int(sub_paths.shape[0]),
                lsmc_price=p_sub,
                standard_error=se_sub,
            )
        )

    notes = [
        "LSMC approximates continuation values by cross-sectional least-squares regression on ITM paths; finite basis introduces slight low-bias relative to exact optimal stopping.",
        "Regression-based exercise decisions depend on discrete exercise dates (steps) and Monte Carlo sampling noise.",
    ]
    if opt == "call" and q <= 0.0 and r >= 0.0:
        notes.append(
            "For a non-dividend-paying American call (q <= 0, r >= 0), early exercise is never theoretically optimal; any early-exercise flags in finite samples reflect regression noise."
        )

    return LongstaffSchwartzResult(
        option_type=opt,
        price=price,
        standard_error=se,
        ci_95_low=price - 1.959963984540054 * se,
        ci_95_high=price + 1.959963984540054 * se,
        paths=n_actual,
        steps=steps,
        basis=basis,
        degree=degree,
        antithetic=antithetic,
        seed=seed,
        early_exercise_path_fraction=early_frac,
        exercised_at_t0=ex_t0,
        crr_american_benchmark=crr_amer,
        bsm_european_benchmark=bsm_euro,
        early_exercise_premium_vs_bsm=price - bsm_euro,
        diff_vs_crr_american=price - crr_amer,
        convergence_series=convergence,
        notes=notes,
    )
