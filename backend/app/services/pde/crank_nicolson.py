import math
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.linalg import solve_banded

from app.services.pricing.binomial import price_binomial_crr
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import (
    ExerciseStyle,
    OptionType,
    intrinsic_value,
    validate_contract_inputs,
    validate_exercise_style,
    validate_option_type,
)

MAX_SPOT_STEPS = 600
MAX_TIME_STEPS = 1000


@dataclass(frozen=True)
class PdeConvergencePoint:
    """Grid-refinement convergence diagnostic point."""

    spot_steps: int
    time_steps: int
    pde_price: float
    error_vs_bsm: float | None
    error_vs_crr: float


@dataclass(frozen=True)
class PdeProfilePoint:
    """Single spatial point from final PDE value curve at t = 0."""

    spot: float
    option_value: float
    intrinsic_value: float


@dataclass(frozen=True)
class CrankNicolsonResult:
    """Crank-Nicolson finite-difference PDE pricing output and verification."""

    option_type: OptionType
    exercise_style: ExerciseStyle
    price: float
    spot_steps: int
    time_steps: int
    s_max: float
    ds: float
    dt: float
    bsm_european_benchmark: float
    crr_benchmark: float
    error_vs_bsm: float | None
    error_vs_crr: float
    grid_peclet_max: float
    rannacher_smoothing_used: bool
    convergence_series: list[PdeConvergencePoint]
    value_profile: list[PdeProfilePoint]
    boundary_assumptions: list[str]
    notes: list[str]


def _psor_solve(
    lower: np.ndarray,
    diag: np.ndarray,
    upper: np.ndarray,
    rhs: np.ndarray,
    payoff: np.ndarray,
    v_init: np.ndarray,
    omega: float = 1.2,
    tol: float = 1e-9,
    max_iter: int = 500,
) -> np.ndarray:
    """Projected Successive Over-Relaxation for American free-boundary constraint V >= payoff."""
    v = np.maximum(v_init.copy(), payoff)
    n = len(diag)
    for _ in range(max_iter):
        max_diff = 0.0
        for i in range(n):
            left = lower[i] * v[i - 1] if i > 0 else 0.0
            right = upper[i] * v[i + 1] if i < n - 1 else 0.0
            gs = (rhs[i] - left - right) / diag[i]
            cand = v[i] + omega * (gs - v[i])
            new_val = cand if cand > payoff[i] else payoff[i]
            diff = abs(new_val - v[i])
            if diff > max_diff:
                max_diff = diff
            v[i] = new_val
        if max_diff < tol:
            break
    return v


def _solve_pde_grid(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType,
    exercise_style: ExerciseStyle,
    spot_steps: int,
    time_steps: int,
    s_max: float,
) -> tuple[float, np.ndarray, np.ndarray, np.ndarray]:
    """Solve Black-Scholes PDE with Rannacher startup + Crank-Nicolson (and PSOR for American)."""
    m = spot_steps
    n_t = time_steps
    dt = time_to_maturity / n_t

    s_grid = np.linspace(0.0, s_max, m + 1, dtype=np.float64)
    payoff = np.maximum(s_grid - strike, 0.0) if option_type == "call" else np.maximum(strike - s_grid, 0.0)
    v = payoff.copy()

    # Interior spatial operator coefficients for i = 1..M-1
    idx = np.arange(1, m, dtype=np.float64)
    sig2 = volatility * volatility
    alpha = 0.5 * (sig2 * idx * idx - (rate - dividend_yield) * idx)
    beta = -(sig2 * idx * idx + rate)
    gamma = 0.5 * (sig2 * idx * idx + (rate - dividend_yield) * idx)

    def boundary_values(tau: float) -> tuple[float, float]:
        if option_type == "call":
            v0 = 0.0
            vmax_eu = max(s_max * math.exp(-dividend_yield * tau) - strike * math.exp(-rate * tau), 0.0)
            vmax = max(vmax_eu, s_max - strike) if exercise_style == "american" else vmax_eu
        else:
            v0_eu = strike * math.exp(-rate * tau)
            v0 = max(v0_eu, strike) if exercise_style == "american" else v0_eu
            vmax = 0.0
        return v0, vmax

    def step_solver(v_curr: np.ndarray, tau_next: float, dt_step: float, theta: float) -> np.ndarray:
        v0_prev, vmax_prev = float(v_curr[0]), float(v_curr[-1])
        v0_next, vmax_next = boundary_values(tau_next)

        # LHS matrix: (I - theta * dt_step * L)
        lhs_lower = -theta * dt_step * alpha
        lhs_diag = 1.0 - theta * dt_step * beta
        lhs_upper = -theta * dt_step * gamma

        # RHS vector: (I + (1 - theta) * dt_step * L) V_curr + boundary contributions
        one_m_theta = 1.0 - theta
        rhs = (
            one_m_theta * dt_step * alpha * v_curr[:-2]
            + (1.0 + one_m_theta * dt_step * beta) * v_curr[1:-1]
            + one_m_theta * dt_step * gamma * v_curr[2:]
        )
        # Apply explicit boundary terms from LHS & RHS
        rhs[0] += theta * dt_step * alpha[0] * v0_next
        rhs[-1] += theta * dt_step * gamma[-1] * vmax_next

        # Note: explicit RHS part at i=1 already used v_curr[0]=v0_prev, and i=M-1 used v_curr[M]=vmax_prev
        _ = (v0_prev, vmax_prev)

        if exercise_style == "european":
            ab = np.zeros((3, m - 1), dtype=np.float64)
            ab[0, 1:] = lhs_upper[:-1]
            ab[1, :] = lhs_diag
            ab[2, :-1] = lhs_lower[1:]
            v_int = solve_banded((1, 1), ab, rhs, overwrite_ab=True, overwrite_b=True)
        else:
            v_int = _psor_solve(lhs_lower, lhs_diag, lhs_upper, rhs, payoff[1:-1], v_curr[1:-1])

        v_next = np.empty_like(v_curr)
        v_next[0] = v0_next
        v_next[1:-1] = v_int
        v_next[-1] = vmax_next
        return v_next

    # Rannacher startup: replace first 2 steps with 4 implicit Euler half-steps (theta=1.0)
    tau = 0.0
    rannacher_steps = min(2, n_t)
    for _ in range(rannacher_steps):
        for _half in range(2):
            tau += 0.5 * dt
            v = step_solver(v, tau, 0.5 * dt, theta=1.0)

    for _ in range(rannacher_steps, n_t):
        tau += dt
        v = step_solver(v, tau, dt, theta=0.5)

    # Interpolate at exact spot via cubic spline
    spline = CubicSpline(s_grid, v)
    price = float(max(float(spline(spot)), 0.0))
    return price, s_grid, v, payoff


def price_pde_crank_nicolson(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "call",
    exercise_style: ExerciseStyle = "european",
    spot_steps: int = 160,
    time_steps: int = 160,
    s_max_multiplier: float = 3.5,
) -> CrankNicolsonResult:
    """
    Solve the dividend-adjusted Black-Scholes PDE using Rannacher-smoothed Crank-Nicolson
    (with PSOR free-boundary projection for American options).
    """
    opt = validate_option_type(option_type)
    style = validate_exercise_style(exercise_style)
    s, k, t, r, q, sigma = validate_contract_inputs(spot, strike, time_to_maturity, rate, dividend_yield, volatility)
    if (
        not isinstance(spot_steps, int)
        or isinstance(spot_steps, bool)
        or spot_steps < 20
        or spot_steps > MAX_SPOT_STEPS
    ):
        raise ValueError(f"spot_steps must be between 20 and {MAX_SPOT_STEPS} (got {spot_steps}).")
    if (
        not isinstance(time_steps, int)
        or isinstance(time_steps, bool)
        or time_steps < 10
        or time_steps > MAX_TIME_STEPS
    ):
        raise ValueError(f"time_steps must be between 10 and {MAX_TIME_STEPS} (got {time_steps}).")
    if s_max_multiplier < 2.0 or s_max_multiplier > 8.0:
        raise ValueError("s_max_multiplier must be between 2.0 and 8.0.")

    s_max = max(s, k) * s_max_multiplier
    bsm_eu = price_black_scholes(s, k, t, r, q, sigma, opt).price
    crr_steps = min(max(time_steps * 2, 300), 1000)
    crr_bench = price_binomial_crr(s, k, t, r, q, sigma, opt, exercise_style=style, steps=crr_steps).price

    if t == 0.0 or sigma == 0.0:
        det_val = crr_bench if t > 0.0 else intrinsic_value(s, k, opt)
        return CrankNicolsonResult(
            option_type=opt,
            exercise_style=style,
            price=det_val,
            spot_steps=spot_steps,
            time_steps=time_steps,
            s_max=s_max,
            ds=s_max / spot_steps,
            dt=0.0 if t == 0.0 else t / time_steps,
            bsm_european_benchmark=bsm_eu,
            crr_benchmark=crr_bench,
            error_vs_bsm=(det_val - bsm_eu) if style == "european" else None,
            error_vs_crr=det_val - crr_bench,
            grid_peclet_max=0.0,
            rannacher_smoothing_used=False,
            convergence_series=[],
            value_profile=[],
            boundary_assumptions=["Boundary case (T=0 or sigma=0) evaluated deterministically."],
            notes=[],
        )

    price, s_grid, v_grid, payoff_grid = _solve_pde_grid(
        s, k, t, r, q, sigma, opt, style, spot_steps, time_steps, s_max
    )

    # Grid Peclet number: |r - q| * S_i * dS / (sigma^2 * S_i^2) = |r - q| / (sigma^2 * i); max at i=1
    peclet_max = abs(r - q) / (sigma * sigma) if sigma > 1e-12 else float("inf")

    # Multi-resolution grid convergence check
    conv_grids = sorted(
        {
            (max(20, spot_steps // 4), max(10, time_steps // 4)),
            (max(20, spot_steps // 2), max(10, time_steps // 2)),
            (spot_steps, time_steps),
        }
    )
    convergence: list[PdeConvergencePoint] = []
    for m_g, n_g in conv_grids:
        if (m_g, n_g) == (spot_steps, time_steps):
            p_g = price
        else:
            p_g, _, _, _ = _solve_pde_grid(s, k, t, r, q, sigma, opt, style, m_g, n_g, s_max)
        convergence.append(
            PdeConvergencePoint(
                spot_steps=m_g,
                time_steps=n_g,
                pde_price=p_g,
                error_vs_bsm=(p_g - bsm_eu) if style == "european" else None,
                error_vs_crr=p_g - crr_bench,
            )
        )

    # Subsample value profile around relevant range [0.3*K, 2.0*K] (up to ~60 points)
    mask = (s_grid >= 0.25 * min(s, k)) & (s_grid <= 2.2 * max(s, k))
    idxs = np.flatnonzero(mask)
    if len(idxs) > 65:
        idxs = idxs[np.linspace(0, len(idxs) - 1, 65, dtype=int)]
    profile = [
        PdeProfilePoint(
            spot=float(s_grid[i]),
            option_value=float(v_grid[i]),
            intrinsic_value=float(payoff_grid[i]),
        )
        for i in idxs
    ]

    boundary_assumptions = [
        f"Spatial domain truncated to [0, {s_max:.2f}] ({s_max_multiplier}x max(S, K)).",
        "Lower Dirichlet BC at S=0: V=0 (call) or discounted/immediate strike (put).",
        "Upper Dirichlet BC at S=S_max: asymptotic discounted forward payoff (call) or 0 (put).",
    ]
    notes = [
        "Uses Rannacher startup (4 implicit Euler half-steps) followed by Crank-Nicolson (theta=0.5) to eliminate strike-kink oscillations.",
        "American early-exercise constraint V >= Intrinsic is enforced via Projected SOR (PSOR) inside each time step.",
    ]
    if peclet_max > 2.0:
        notes.append(
            f"Max grid Peclet number ({peclet_max:.2f}) exceeds 2.0; high drift-to-diffusion ratio may require finer spatial grids."
        )

    return CrankNicolsonResult(
        option_type=opt,
        exercise_style=style,
        price=price,
        spot_steps=spot_steps,
        time_steps=time_steps,
        s_max=s_max,
        ds=s_max / spot_steps,
        dt=t / time_steps,
        bsm_european_benchmark=bsm_eu,
        crr_benchmark=crr_bench,
        error_vs_bsm=(price - bsm_eu) if style == "european" else None,
        error_vs_crr=price - crr_bench,
        grid_peclet_max=peclet_max,
        rannacher_smoothing_used=True,
        convergence_series=convergence,
        value_profile=profile,
        boundary_assumptions=boundary_assumptions,
        notes=notes,
    )
