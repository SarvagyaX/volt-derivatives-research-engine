import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from app.services.pricing.validation import validate_finite
from app.services.surfaces.svi import SviArbitrageCheck


@dataclass(frozen=True)
class SsviParams:
    """Joint Power-Law SSVI surface parameters."""

    rho: float
    eta: float
    gamma: float
    atm_total_variances: dict[float, float]


@dataclass(frozen=True)
class SsviPointResidual:
    """Observed vs Joint SSVI fitted point with residual diagnostics."""

    maturity_years: float
    strike: float
    log_moneyness: float
    observed_iv: float
    fitted_iv: float
    observed_total_variance: float
    fitted_total_variance: float
    iv_residual: float


@dataclass(frozen=True)
class SsviSliceDiagnostics:
    """Per-maturity SSVI fit metrics and Gatheral butterfly check."""

    maturity_years: float
    atm_total_variance: float
    atm_iv: float
    phi_theta: float
    sufficient_butterfly_lhs1: float
    sufficient_butterfly_lhs2: float
    sufficient_butterfly_satisfied: bool
    numerical_butterfly_free: bool
    min_g_value: float
    min_g_log_moneyness: float
    rmse_iv: float


@dataclass(frozen=True)
class SsviArbitrageReport:
    """Machine-readable SSVI arbitrage diagnostics distinguishing constraints from post-checks."""

    constraints_enforced_in_calibration: list[str]
    post_calibration_checks_performed: list[str]
    sufficient_conditions_satisfied: bool
    sufficient_condition_note: str
    theta_monotone_non_decreasing: bool
    numerical_calendar_arbitrage_free: bool
    numerical_butterfly_arbitrage_free: bool
    min_calendar_diff: float
    min_g_value: float
    unresolved_violations: list[str]


@dataclass(frozen=True)
class SsviFitResult:
    """Complete joint SSVI calibration output across multiple maturities."""

    params: SsviParams
    constrained_mode: bool
    converged: bool
    optimizer_status: int
    optimizer_message: str
    iterations: int
    rmse_total_variance: float
    rmse_iv: float
    max_abs_iv_error: float
    points: list[SsviPointResidual]
    slice_diagnostics: list[SsviSliceDiagnostics]
    arbitrage_report: SsviArbitrageReport
    assumptions: list[str]


def _phi_power_law(theta: np.ndarray | float, eta: float, gamma: float) -> np.ndarray:
    th = np.maximum(np.asarray(theta, dtype=np.float64), 1e-12)
    return eta * np.power(th, -gamma) * np.power(1.0 + th, -(1.0 - gamma))


def evaluate_ssvi_total_variance(
    k: np.ndarray | float,
    theta: float,
    rho: float,
    eta: float,
    gamma: float,
) -> np.ndarray:
    """
    Evaluate Gatheral-Jacquier SSVI total implied variance:
      w(k, theta) = (theta / 2) * (1 + rho * phi * k + sqrt((phi * k + rho)^2 + (1 - rho^2)))
    with power-law phi(theta) = eta * theta^(-gamma) * (1 + theta)^(-(1 - gamma)).
    """
    k_arr = np.asarray(k, dtype=np.float64)
    phi = float(_phi_power_law(theta, eta, gamma))
    pk = phi * k_arr
    one_minus_r2 = max(1.0 - rho * rho, 1e-12)
    rad = np.sqrt(np.power(pk + rho, 2) + one_minus_r2)
    return 0.5 * theta * (1.0 + rho * pk + rad)


def _ssvi_derivatives(
    k: np.ndarray, theta: float, rho: float, eta: float, gamma: float
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Analytical first and second log-moneyness derivatives for SSVI Gatheral g(k) check."""
    phi = float(_phi_power_law(theta, eta, gamma))
    u = phi * k + rho
    one_minus_r2 = max(1.0 - rho * rho, 1e-12)
    rad = np.sqrt(u * u + one_minus_r2)

    w = 0.5 * theta * (1.0 + rho * phi * k + rad)
    wp = 0.5 * theta * phi * (rho + u / rad)
    wpp = 0.5 * theta * (phi * phi) * one_minus_r2 / np.power(rad, 3)
    return w, wp, wpp


def calibrate_joint_ssvi(
    observations: list[tuple[float, float, float]],
    spot: float,
    rate: float,
    dividend_yield: float = 0.0,
    enforce_sufficient_conditions: bool = True,
) -> SsviFitResult:
    """
    Jointly calibrate Power-Law SSVI parameters (rho, eta, gamma, {theta_T}) across multiple
    maturity slices.

    observations: list of (maturity_years, strike, observed_iv).
    """
    s = validate_finite("spot", spot)
    r = validate_finite("rate", rate)
    q = validate_finite("dividend_yield", dividend_yield)
    if s <= 0.0:
        raise ValueError("spot must be strictly positive.")
    if len(observations) < 6:
        raise ValueError("At least 6 total strike-maturity observations are required for SSVI.")

    by_t: dict[float, list[tuple[float, float]]] = {}
    for mat_raw, k_raw, iv_raw in observations:
        t = round(validate_finite("maturity_years", mat_raw), 6)
        k = validate_finite("strike", k_raw)
        iv = validate_finite("observed_iv", iv_raw)
        if t <= 0.0 or k <= 0.0 or iv <= 0.0:
            raise ValueError("All SSVI maturities, strikes, and implied volatilities must be > 0.")
        by_t.setdefault(t, []).append((k, iv))

    maturities = sorted(by_t.keys())
    if len(maturities) < 2:
        raise ValueError("Joint SSVI calibration requires at least 2 distinct maturities.")

    # Flatten observations and estimate initial ATM total variances theta_j
    t_indices: list[int] = []
    mat_flat: list[float] = []
    strike_flat: list[float] = []
    log_m_flat: list[float] = []
    iv_flat: list[float] = []
    w_flat: list[float] = []
    theta_init: list[float] = []

    for m_idx, t_val in enumerate(maturities):
        fwd = s * math.exp((r - q) * t_val)
        slice_rows = sorted(by_t[t_val], key=lambda x: x[0])
        ks = np.array([row[0] for row in slice_rows], dtype=np.float64)
        ivs = np.array([row[1] for row in slice_rows], dtype=np.float64)
        lm = np.log(ks / fwd)
        ws = (ivs**2) * t_val
        atm_w = float(np.interp(0.0, lm, ws))
        theta_init.append(max(atm_w, 1e-5))
        for j in range(len(slice_rows)):
            t_indices.append(m_idx)
            mat_flat.append(t_val)
            strike_flat.append(float(ks[j]))
            log_m_flat.append(float(lm[j]))
            iv_flat.append(float(ivs[j]))
            w_flat.append(float(ws[j]))

    # Parameter vector: [rho, eta, gamma, theta_0, d_theta_1, ..., d_theta_{M-1}] when constrained
    # where theta_m = theta_0 + sum_{j=1}^m d_theta_j guarantees monotone non-decreasing theta!
    m_count = len(maturities)
    t_idx_arr = np.array(t_indices, dtype=int)
    lm_arr = np.array(log_m_flat, dtype=np.float64)
    w_obs_arr = np.array(w_flat, dtype=np.float64)
    iv_obs_arr = np.array(iv_flat, dtype=np.float64)
    mat_arr = np.array(mat_flat, dtype=np.float64)

    def unpack_thetas(x: np.ndarray) -> np.ndarray:
        if enforce_sufficient_conditions:
            th0 = x[3]
            incs = x[4:]
            return np.concatenate([[th0], th0 + np.cumsum(incs)])
        return x[3:]

    if enforce_sufficient_conditions:
        d_thetas = [max(theta_init[i] - theta_init[i - 1], 1e-4) for i in range(1, m_count)]
        # Ensure monotone starting thetas
        lb = np.array([-0.98, 1e-3, 0.01, 1e-5] + [0.0] * (m_count - 1), dtype=np.float64)
        ub = np.array([0.98, 4.0, 0.50, 5.0] + [5.0] * (m_count - 1), dtype=np.float64)
        x0_base = np.array([-0.35, 0.80, 0.35, theta_init[0]] + d_thetas, dtype=np.float64)
    else:
        lb = np.array([-0.995, 1e-4, 0.001] + [1e-5] * m_count, dtype=np.float64)
        ub = np.array([0.995, 6.0, 0.99] + [5.0] * m_count, dtype=np.float64)
        x0_base = np.array([-0.35, 0.80, 0.35] + theta_init, dtype=np.float64)

    def residual_fn(x: np.ndarray) -> np.ndarray:
        rho = float(x[0])
        eta = float(x[1])
        gamma = float(x[2])
        thetas = unpack_thetas(x)
        w_pred = np.empty_like(w_obs_arr)
        for j in range(m_count):
            mask = t_idx_arr == j
            w_pred[mask] = evaluate_ssvi_total_variance(
                lm_arr[mask], float(thetas[j]), rho, eta, gamma
            )
        res = w_pred - w_obs_arr
        if enforce_sufficient_conditions:
            # Penalize violations of Gatheral-Jacquier Theorem 4.2 sufficient bounds:
            # theta * phi(theta) * (1 + |rho|) < 4  and  theta * phi(theta)^2 * (1 + |rho|) <= 4
            phis = _phi_power_law(thetas, eta, gamma)
            c1 = thetas * phis * (1.0 + abs(rho)) - 3.95
            c2 = thetas * (phis**2) * (1.0 + abs(rho)) - 3.95
            pen = np.concatenate([np.maximum(0.0, c1) * 5.0, np.maximum(0.0, c2) * 5.0])
            return np.concatenate([res, pen])
        return res

    starts = [
        x0_base,
        np.concatenate([[-0.55, 0.45, 0.25], x0_base[3:]]),
        np.concatenate([[0.0, 0.60, 0.40], x0_base[3:]]),
    ]

    best = None
    for st in starts:
        st_c = np.clip(st, lb + 1e-6, ub - 1e-6)
        opt = least_squares(
            residual_fn,
            st_c,
            bounds=(lb, ub),
            method="trf",
            ftol=1e-11,
            xtol=1e-11,
            gtol=1e-11,
            max_nfev=1200,
        )
        if best is None or opt.cost < best.cost:
            best = opt

    assert best is not None
    rho_f = float(best.x[0])
    eta_f = float(best.x[1])
    gamma_f = float(best.x[2])
    thetas_f = unpack_thetas(best.x)

    theta_map = {maturities[j]: float(thetas_f[j]) for j in range(m_count)}
    params = SsviParams(
        rho=rho_f, eta=eta_f, gamma=gamma_f, atm_total_variances=theta_map
    )

    # Compute fitted IVs and residuals
    w_fit_all = np.empty_like(w_obs_arr)
    for j in range(m_count):
        mask = t_idx_arr == j
        w_fit_all[mask] = np.maximum(
            evaluate_ssvi_total_variance(lm_arr[mask], float(thetas_f[j]), rho_f, eta_f, gamma_f),
            1e-12,
        )
    iv_fit_all = np.sqrt(w_fit_all / mat_arr)
    iv_err_all = iv_fit_all - iv_obs_arr

    points = [
        SsviPointResidual(
            maturity_years=float(mat_arr[i]),
            strike=float(strike_flat[i]),
            log_moneyness=float(lm_arr[i]),
            observed_iv=float(iv_obs_arr[i]),
            fitted_iv=float(iv_fit_all[i]),
            observed_total_variance=float(w_obs_arr[i]),
            fitted_total_variance=float(w_fit_all[i]),
            iv_residual=float(iv_err_all[i]),
        )
        for i in range(len(mat_arr))
    ]

    # Per-slice diagnostics + numerical g(k) butterfly check
    k_grid = np.linspace(-1.0, 1.0, 401)
    slice_diags: list[SsviSliceDiagnostics] = []
    min_g_overall = float("inf")
    all_suff_bfly = True
    all_num_bfly = True

    for j, t_val in enumerate(maturities):
        th = float(thetas_f[j])
        phi = float(_phi_power_law(th, eta_f, gamma_f))
        lhs1 = th * phi * (1.0 + abs(rho_f))
        lhs2 = th * (phi**2) * (1.0 + abs(rho_f))
        suff_bfly = (lhs1 < 4.0) and (lhs2 <= 4.0)
        if not suff_bfly:
            all_suff_bfly = False

        w_g, wp_g, wpp_g = _ssvi_derivatives(k_grid, th, rho_f, eta_f, gamma_f)
        safe_w = np.maximum(w_g, 1e-12)
        g_vals = (
            np.power(1.0 - (k_grid * wp_g) / (2.0 * safe_w), 2)
            - 0.25 * (wp_g**2) * (1.0 / safe_w + 0.25)
            + 0.5 * wpp_g
        )
        idx_min = int(np.argmin(g_vals))
        min_g = float(g_vals[idx_min])
        min_g_k = float(k_grid[idx_min])
        num_bfly = (float(np.min(w_g)) > 1e-10) and (min_g >= -1e-7)
        if not num_bfly:
            all_num_bfly = False
        min_g_overall = min(min_g_overall, min_g)

        mask = t_idx_arr == j
        rmse_slice = float(np.sqrt(np.mean(iv_err_all[mask] ** 2)))
        slice_diags.append(
            SsviSliceDiagnostics(
                maturity_years=t_val,
                atm_total_variance=th,
                atm_iv=math.sqrt(th / t_val),
                phi_theta=phi,
                sufficient_butterfly_lhs1=lhs1,
                sufficient_butterfly_lhs2=lhs2,
                sufficient_butterfly_satisfied=suff_bfly,
                numerical_butterfly_free=num_bfly,
                min_g_value=min_g,
                min_g_log_moneyness=min_g_k,
                rmse_iv=rmse_slice,
            )
        )

    # Cross-maturity monotonicity & numerical calendar check
    theta_mono = all(
        thetas_f[j + 1] >= thetas_f[j] - 1e-10 for j in range(m_count - 1)
    )
    k_cal_grid = np.linspace(-0.6, 0.6, 61)
    w_slices = [
        evaluate_ssvi_total_variance(k_cal_grid, float(thetas_f[j]), rho_f, eta_f, gamma_f)
        for j in range(m_count)
    ]
    min_cal_diff = float("inf")
    for j in range(m_count - 1):
        diff = float(np.min(w_slices[j + 1] - w_slices[j]))
        min_cal_diff = min(min_cal_diff, diff)
    num_cal_free = min_cal_diff >= -1e-7

    unresolved: list[str] = []
    if not theta_mono:
        unresolved.append("ATM total variance theta_T is not monotone across maturities.")
    if not num_cal_free:
        unresolved.append(
            f"Calendar-spread variance monotonicity violated numerically (min diff={min_cal_diff:.4e})."
        )
    if not all_num_bfly:
        unresolved.append(
            f"Butterfly density condition g(k) >= 0 violated numerically (min g={min_g_overall:.4e})."
        )

    constraints_enforced = (
        [
            "Parameter bounds: |rho| <= 0.98, eta > 0, gamma in [0.01, 0.50].",
            "Non-decreasing ATM total variance parameterization: theta_j = theta_0 + sum(delta_theta >= 0).",
            "Soft penalty on Gatheral-Jacquier Theorem 4.2 sufficient butterfly bounds (theta*phi*(1+|rho|) < 4 and theta*phi^2*(1+|rho|) <= 4).",
        ]
        if enforce_sufficient_conditions
        else ["Unconstrained SSVI bounds only: |rho| < 0.995, eta > 0, gamma in (0, 1)."]
    )
    post_checks = [
        "Numerical Gatheral butterfly test g(k) >= 0 on k in [-1.0, 1.0] for every maturity slice.",
        "Numerical calendar-spread test w(k, T_{j+1}) - w(k, T_j) >= 0 on k in [-0.6, 0.6].",
        "Explicit evaluation of Gatheral-Jacquier Theorem 4.2 sufficient conditions.",
    ]

    arb_report = SsviArbitrageReport(
        constraints_enforced_in_calibration=constraints_enforced,
        post_calibration_checks_performed=post_checks,
        sufficient_conditions_satisfied=theta_mono and all_suff_bfly and (gamma_f <= 0.5),
        sufficient_condition_note=(
            "Gatheral-Jacquier SSVI conditions are sufficient (not strictly necessary) for static "
            "arbitrage absence; passing or failing them does not substitute for direct g(k) and "
            "calendar-spread checks, nor does it guarantee dynamic arbitrage freedom."
        ),
        theta_monotone_non_decreasing=theta_mono,
        numerical_calendar_arbitrage_free=num_cal_free,
        numerical_butterfly_arbitrage_free=all_num_bfly,
        min_calendar_diff=min_cal_diff,
        min_g_value=min_g_overall,
        unresolved_violations=unresolved,
    )

    assumptions = [
        "Power-Law SSVI models total implied variance jointly across all maturities via w(k, theta_T).",
        "Constrained mode enforces monotone theta_T and penalizes violations of Gatheral-Jacquier sufficient conditions.",
    ]

    _ = SviArbitrageCheck  # imported only for cross-reference typing clarity
    return SsviFitResult(
        params=params,
        constrained_mode=enforce_sufficient_conditions,
        converged=bool(best.success),
        optimizer_status=int(best.status),
        optimizer_message=str(best.message),
        iterations=int(best.nfev),
        rmse_total_variance=float(np.sqrt(np.mean((w_fit_all - w_obs_arr) ** 2))),
        rmse_iv=float(np.sqrt(np.mean(iv_err_all**2))),
        max_abs_iv_error=float(np.max(np.abs(iv_err_all))),
        points=points,
        slice_diagnostics=slice_diags,
        arbitrage_report=arb_report,
        assumptions=assumptions,
    )
