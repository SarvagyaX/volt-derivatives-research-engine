import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from app.services.pricing.validation import validate_finite


@dataclass(frozen=True)
class SviParams:
    """Raw SVI total implied variance parameters."""

    a: float
    b: float
    rho: float
    m: float
    sigma: float


@dataclass(frozen=True)
class SviSmilePoint:
    """Observed vs SVI-fitted point along a maturity slice."""

    strike: float
    log_moneyness: float
    observed_iv: float
    fitted_iv: float
    observed_total_variance: float
    fitted_total_variance: float
    iv_residual: float


@dataclass(frozen=True)
class SviArbitrageCheck:
    """Gatheral butterfly and total-variance positivity diagnostics for one SVI slice."""

    non_negative_variance: bool
    min_total_variance: float
    butterfly_arbitrage_free: bool
    min_g_value: float
    min_g_log_moneyness: float
    valid_parameter_constraints: bool
    warnings: list[str]


@dataclass(frozen=True)
class SviFitResult:
    """Result of calibrating raw SVI to a single-maturity implied volatility slice."""

    maturity_years: float
    forward_price: float
    params: SviParams
    converged: bool
    iterations: int
    rmse_total_variance: float
    rmse_iv: float
    max_abs_iv_error: float
    points: list[SviSmilePoint]
    arbitrage: SviArbitrageCheck
    assumptions: list[str]


def evaluate_raw_svi_variance(k: np.ndarray | float, params: SviParams) -> np.ndarray:
    """Evaluate raw SVI total implied variance w(k) = a + b*(rho*(k-m) + sqrt((k-m)^2 + sigma^2))."""
    k_arr = np.asarray(k, dtype=np.float64)
    dx = k_arr - params.m
    disc = np.sqrt(dx * dx + params.sigma * params.sigma)
    return params.a + params.b * (params.rho * dx + disc)


def evaluate_svi_derivatives(k: np.ndarray, params: SviParams) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return (w, dw/dk, d2w/dk2) analytically for raw SVI."""
    dx = k - params.m
    s2 = params.sigma * params.sigma
    r_val = np.sqrt(dx * dx + s2)
    w = params.a + params.b * (params.rho * dx + r_val)
    wp = params.b * (params.rho + dx / r_val)
    wpp = params.b * s2 / np.power(r_val, 3)
    return w, wp, wpp


def check_svi_slice_arbitrage(
    params: SviParams,
    k_grid: np.ndarray | None = None,
) -> SviArbitrageCheck:
    """
    Diagnose static no-arbitrage conditions for raw SVI using Gatheral's g(k) butterfly test
    and total variance positivity.
    """
    grid = k_grid if k_grid is not None else np.linspace(-1.0, 1.0, 401)
    w, wp, wpp = evaluate_svi_derivatives(grid, params)

    min_w = float(np.min(w))
    non_neg_var = min_w > 1e-10
    valid_constraints = (
        params.b >= 0.0
        and abs(params.rho) < 1.0
        and params.sigma > 0.0
        and (params.a + params.b * params.sigma * math.sqrt(max(1.0 - params.rho**2, 0.0))) >= 0.0
    )

    # Guard against division by zero in g(k) if w <= 0
    safe_w = np.maximum(w, 1e-12)
    term1 = np.power(1.0 - (grid * wp) / (2.0 * safe_w), 2)
    term2 = 0.25 * (wp * wp) * (1.0 / safe_w + 0.25)
    g = term1 - term2 + 0.5 * wpp

    min_idx = int(np.argmin(g))
    min_g = float(g[min_idx])
    min_g_k = float(grid[min_idx])
    butterfly_ok = non_neg_var and (min_g >= -1e-7)

    warnings: list[str] = []
    if not valid_constraints:
        warnings.append("SVI parameters violate theoretical positivity/slope constraints.")
    if not non_neg_var:
        warnings.append(f"Negative or zero total variance detected (min w={min_w:.6e}).")
    if not butterfly_ok:
        warnings.append(f"Butterfly arbitrage condition g(k) >= 0 violated (min g={min_g:.4e} at k={min_g_k:.3f}).")

    return SviArbitrageCheck(
        non_negative_variance=non_neg_var,
        min_total_variance=min_w,
        butterfly_arbitrage_free=butterfly_ok,
        min_g_value=min_g,
        min_g_log_moneyness=min_g_k,
        valid_parameter_constraints=valid_constraints,
        warnings=warnings,
    )


def fit_raw_svi(
    strikes: list[float],
    observed_ivs: list[float],
    spot: float,
    maturity_years: float,
    rate: float,
    dividend_yield: float = 0.0,
) -> SviFitResult:
    """
    Calibrate raw SVI parameters (a, b, rho, m, sigma) to implied volatilities at one maturity.

    Uses bounded nonlinear least squares minimizing total implied variance residuals.
    """
    s = validate_finite("spot", spot)
    t = validate_finite("maturity_years", maturity_years)
    r = validate_finite("rate", rate)
    q = validate_finite("dividend_yield", dividend_yield)
    if s <= 0.0 or t <= 0.0:
        raise ValueError("spot and maturity_years must be strictly positive for SVI calibration.")
    if len(strikes) != len(observed_ivs):
        raise ValueError("strikes and observed_ivs must have the same length.")
    if len(strikes) < 5:
        raise ValueError("At least 5 strike/IV observations are required to fit 5-parameter SVI.")

    k_arr = np.array([validate_finite("strike", st) for st in strikes], dtype=np.float64)
    iv_arr = np.array([validate_finite("iv", iv) for iv in observed_ivs], dtype=np.float64)
    if np.any(k_arr <= 0.0) or np.any(iv_arr <= 0.0):
        raise ValueError("All strikes and observed implied volatilities must be positive.")

    forward = s * math.exp((r - q) * t)
    log_m = np.log(k_arr / forward)
    order = np.argsort(log_m)
    k_arr = k_arr[order]
    iv_arr = iv_arr[order]
    log_m = log_m[order]

    w_obs = (iv_arr**2) * t
    w_min_obs = float(np.min(w_obs))
    w_atm_est = float(np.interp(0.0, log_m, w_obs))

    # Reasonable bounds preserving SVI regularity (b >= 0, |rho| < 1, sigma > 0)
    lb = np.array([-max(w_atm_est * 2.0, 0.5), 1e-5, -0.995, -2.0, 1e-4], dtype=np.float64)
    ub = np.array([max(np.max(w_obs) * 2.0, 2.0), 5.0, 0.995, 2.0, 2.0], dtype=np.float64)

    def residuals(x: np.ndarray) -> np.ndarray:
        p = SviParams(a=float(x[0]), b=float(x[1]), rho=float(x[2]), m=float(x[3]), sigma=float(x[4]))
        w_hat = evaluate_raw_svi_variance(log_m, p)
        # Soft penalty if minimum variance dips negative
        min_theo = p.a + p.b * p.sigma * math.sqrt(max(1.0 - p.rho**2, 1e-6))
        penalty = np.array([max(0.0, 1e-6 - min_theo) * 50.0])
        return np.concatenate([w_hat - w_obs, penalty])

    starts = [
        np.array([0.85 * w_min_obs, 0.15, -0.35, 0.0, 0.12]),
        np.array([0.5 * w_min_obs, 0.25, -0.60, 0.05, 0.20]),
        np.array([0.90 * w_min_obs, 0.08, 0.0, -0.02, 0.10]),
    ]

    best_res = None
    for x0 in starts:
        x0_clipped = np.clip(x0, lb + 1e-6, ub - 1e-6)
        res = least_squares(
            residuals,
            x0_clipped,
            bounds=(lb, ub),
            method="trf",
            ftol=1e-12,
            xtol=1e-12,
            gtol=1e-12,
            max_nfev=800,
        )
        if best_res is None or res.cost < best_res.cost:
            best_res = res

    assert best_res is not None
    fitted_params = SviParams(
        a=float(best_res.x[0]),
        b=float(best_res.x[1]),
        rho=float(best_res.x[2]),
        m=float(best_res.x[3]),
        sigma=float(best_res.x[4]),
    )

    w_fit = np.maximum(evaluate_raw_svi_variance(log_m, fitted_params), 1e-12)
    iv_fit = np.sqrt(w_fit / t)
    iv_err = iv_fit - iv_arr

    points = [
        SviSmilePoint(
            strike=float(k_arr[i]),
            log_moneyness=float(log_m[i]),
            observed_iv=float(iv_arr[i]),
            fitted_iv=float(iv_fit[i]),
            observed_total_variance=float(w_obs[i]),
            fitted_total_variance=float(w_fit[i]),
            iv_residual=float(iv_err[i]),
        )
        for i in range(len(k_arr))
    ]

    arb = check_svi_slice_arbitrage(fitted_params)
    assumptions = [
        "Raw SVI models total implied variance w(k) = a + b*(rho*(k-m) + sqrt((k-m)^2 + sigma^2)) against log-forward moneyness k = ln(K/F).",
        "Nonlinear least squares minimizes total variance error; parameter bounds enforce b > 0, |rho| < 1, sigma > 0.",
        "Individual-slice SVI calibration does not automatically guarantee cross-maturity calendar-spread arbitrage freedom.",
    ]

    return SviFitResult(
        maturity_years=t,
        forward_price=forward,
        params=fitted_params,
        converged=bool(best_res.success),
        iterations=int(best_res.nfev),
        rmse_total_variance=float(np.sqrt(np.mean((w_fit - w_obs) ** 2))),
        rmse_iv=float(np.sqrt(np.mean(iv_err**2))),
        max_abs_iv_error=float(np.max(np.abs(iv_err))),
        points=points,
        arbitrage=arb,
        assumptions=assumptions,
    )
