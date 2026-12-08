import math
from dataclasses import dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator

from app.services.implied_volatility.solver import solve_implied_volatility
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import OptionType, validate_finite, validate_option_type
from app.services.surfaces.ssvi import (
    SsviFitResult,
    calibrate_joint_ssvi,
    evaluate_ssvi_total_variance,
)
from app.services.surfaces.svi import SviFitResult, evaluate_raw_svi_variance, fit_raw_svi


@dataclass(frozen=True)
class SurfaceQuoteInput:
    """Single option quote used to construct an implied volatility surface."""

    strike: float
    maturity_years: float
    market_price: float
    option_type: OptionType = "call"
    rate: float | None = None
    dividend_yield: float | None = None


@dataclass(frozen=True)
class ExtractedIvPoint:
    """IV extraction outcome and diagnostics for one option contract."""

    strike: float
    maturity_years: float
    market_price: float
    option_type: OptionType
    implied_volatility: float | None
    converged: bool
    iterations: int
    pricing_error: float | None
    method_used: str
    failure_reason: str | None
    log_moneyness: float
    total_variance: float | None


@dataclass(frozen=True)
class TermStructurePoint:
    """Summary ATM and skew metrics per maturity slice."""

    maturity_years: float
    atm_iv: float
    skew_90_110: float | None
    min_iv: float
    max_iv: float
    valid_quotes: int


@dataclass(frozen=True)
class CalendarViolation:
    """Cross-maturity total variance decreasing violation."""

    t_short: float
    t_long: float
    log_moneyness: float
    variance_short: float
    variance_long: float


@dataclass(frozen=True)
class SurfaceArbitrageReport:
    """Aggregate static arbitrage checks across the surface."""

    calendar_arbitrage_free: bool
    calendar_violations: list[CalendarViolation]
    butterfly_violations_by_maturity: dict[float, str]
    extrapolation_warnings: list[str]
    overall_warnings: list[str]


@dataclass(frozen=True)
class SurfaceBuildResult:
    """Complete multi-strike, multi-expiry IV surface, interpolation grid, Raw SVI & Joint SSVI fits."""

    spot: float
    rate: float
    dividend_yield: float
    data_mode: str
    is_synthetic: bool
    extracted_points: list[ExtractedIvPoint]
    rejected_count: int
    strikes_grid: list[float]
    maturities_grid: list[float]
    iv_grid: list[list[float]]
    ssvi_iv_grid: list[list[float]] | None
    term_structure: list[TermStructurePoint]
    svi_fits: list[SviFitResult]
    ssvi_fit: SsviFitResult | None
    raw_svi_overall_rmse_iv: float | None
    arbitrage_report: SurfaceArbitrageReport
    methodology_notes: list[str]


def _interpolate_smile_total_var(
    strikes: np.ndarray,
    total_vars: np.ndarray,
    query_strikes: np.ndarray,
) -> tuple[np.ndarray, bool]:
    """Interpolate total variance across strike using PCHIP with flat boundary clamping."""
    if len(strikes) == 1:
        return np.full_like(query_strikes, total_vars[0], dtype=np.float64), False
    order = np.argsort(strikes)
    xs = strikes[order]
    ys = total_vars[order]
    interp = PchipInterpolator(xs, ys, extrapolate=False)
    out = interp(query_strikes)
    extrapolated = bool(np.any(query_strikes < xs[0]) or np.any(query_strikes > xs[-1]))
    out = np.where(query_strikes < xs[0], ys[0], out)
    out = np.where(query_strikes > xs[-1], ys[-1], out)
    return np.maximum(out, 1e-12), extrapolated


def build_implied_volatility_surface(
    spot: float,
    rate: float,
    dividend_yield: float,
    quotes: list[SurfaceQuoteInput],
    data_mode: str = "user_imported",
    is_synthetic: bool = False,
    strike_grid_points: int = 25,
    fit_svi_slices: bool = True,
    fit_joint_ssvi: bool = True,
    enforce_ssvi_constraints: bool = True,
) -> SurfaceBuildResult:
    """
    Extract implied volatilities across multi-strike/multi-expiry quotes, construct an interpolated
    3D grid, optionally calibrate SVI per maturity, and run static arbitrage diagnostics.
    """
    s = validate_finite("spot", spot)
    r_default = validate_finite("rate", rate)
    q_default = validate_finite("dividend_yield", dividend_yield)
    if s <= 0.0:
        raise ValueError("spot must be strictly positive.")
    if not quotes:
        raise ValueError("At least one option quote is required to build an IV surface.")
    if strike_grid_points < 5 or strike_grid_points > 80:
        raise ValueError("strike_grid_points must be between 5 and 80.")

    extracted: list[ExtractedIvPoint] = []
    valid_by_t: dict[float, list[ExtractedIvPoint]] = {}

    for q_in in quotes:
        k = validate_finite("strike", q_in.strike)
        t = validate_finite("maturity_years", q_in.maturity_years)
        mkt = validate_finite("market_price", q_in.market_price)
        opt = validate_option_type(q_in.option_type)
        r_val = validate_finite("rate", q_in.rate) if q_in.rate is not None else r_default
        q_val = validate_finite("dividend_yield", q_in.dividend_yield) if q_in.dividend_yield is not None else q_default

        if k <= 0.0 or t <= 0.0 or mkt < 0.0:
            extracted.append(
                ExtractedIvPoint(
                    strike=k,
                    maturity_years=t,
                    market_price=mkt,
                    option_type=opt,
                    implied_volatility=None,
                    converged=False,
                    iterations=0,
                    pricing_error=None,
                    method_used="rejected_invalid_input",
                    failure_reason="Strike and maturity must be > 0 and market_price >= 0.",
                    log_moneyness=0.0,
                    total_variance=None,
                )
            )
            continue

        fwd = s * math.exp((r_val - q_val) * t)
        log_m = math.log(k / fwd)
        iv_res = solve_implied_volatility(
            market_price=mkt,
            spot=s,
            strike=k,
            time_to_maturity=t,
            rate=r_val,
            dividend_yield=q_val,
            option_type=opt,
            tolerance=1e-8,
            max_iterations=100,
        )
        tot_var = (
            (iv_res.implied_volatility**2) * t if iv_res.converged and iv_res.implied_volatility is not None else None
        )
        pt = ExtractedIvPoint(
            strike=k,
            maturity_years=t,
            market_price=mkt,
            option_type=opt,
            implied_volatility=iv_res.implied_volatility,
            converged=iv_res.converged,
            iterations=iv_res.iterations,
            pricing_error=iv_res.pricing_error,
            method_used=iv_res.method_used,
            failure_reason=iv_res.failure_reason,
            log_moneyness=log_m,
            total_variance=tot_var,
        )
        extracted.append(pt)
        if pt.converged and pt.implied_volatility is not None and pt.implied_volatility > 0.0:
            t_key = round(t, 6)
            valid_by_t.setdefault(t_key, []).append(pt)

    rejected_count = sum(1 for pt in extracted if not pt.converged or pt.implied_volatility is None)
    if not valid_by_t:
        raise ValueError(
            "No valid option quotes converged to a positive implied volatility. "
            "Verify option prices lie within European no-arbitrage bounds."
        )

    sorted_mats = sorted(valid_by_t.keys())
    all_valid_strikes = [pt.strike for pts in valid_by_t.values() for pt in pts]
    k_min = min(all_valid_strikes)
    k_max = max(all_valid_strikes)
    if math.isclose(k_min, k_max):
        k_min = max(s * 0.8, 0.01)
        k_max = s * 1.2

    strikes_grid = np.linspace(k_min, k_max, strike_grid_points, dtype=np.float64)
    iv_grid: list[list[float]] = []
    term_structure: list[TermStructurePoint] = []
    svi_fits: list[SviFitResult] = []
    butterfly_violations: dict[float, str] = {}
    extrap_warnings: list[str] = []

    for t_val in sorted_mats:
        slice_pts = valid_by_t[t_val]
        # Aggregate duplicate strikes at same maturity by averaging converged IVs
        by_strike: dict[float, list[float]] = {}
        for pt in slice_pts:
            by_strike.setdefault(pt.strike, []).append(pt.implied_volatility or 0.0)
        uniq_k = np.array(sorted(by_strike.keys()), dtype=np.float64)
        uniq_iv = np.array([float(np.mean(by_strike[k])) for k in uniq_k], dtype=np.float64)
        uniq_w = (uniq_iv**2) * t_val

        row_w, had_extrap = _interpolate_smile_total_var(uniq_k, uniq_w, strikes_grid)
        if had_extrap:
            extrap_warnings.append(
                f"T={t_val:.3f}y smile clamped outside observed strikes [{uniq_k[0]:.2f}, {uniq_k[-1]:.2f}]."
            )
        row_iv = np.sqrt(row_w / t_val)
        iv_grid.append([float(v) for v in row_iv])

        atm_w, _ = _interpolate_smile_total_var(uniq_k, uniq_w, np.array([s]))
        atm_iv = float(math.sqrt(float(atm_w[0]) / t_val))

        skew = None
        if uniq_k[0] <= 0.92 * s and uniq_k[-1] >= 1.08 * s:
            w_wings, _ = _interpolate_smile_total_var(uniq_k, uniq_w, np.array([0.90 * s, 1.10 * s]))
            iv_90 = math.sqrt(float(w_wings[0]) / t_val)
            iv_110 = math.sqrt(float(w_wings[1]) / t_val)
            skew = float(iv_90 - iv_110)

        term_structure.append(
            TermStructurePoint(
                maturity_years=t_val,
                atm_iv=atm_iv,
                skew_90_110=skew,
                min_iv=float(np.min(uniq_iv)),
                max_iv=float(np.max(uniq_iv)),
                valid_quotes=len(slice_pts),
            )
        )

        if fit_svi_slices and len(uniq_k) >= 5:
            svi_res = fit_raw_svi(
                strikes=[float(x) for x in uniq_k],
                observed_ivs=[float(x) for x in uniq_iv],
                spot=s,
                maturity_years=t_val,
                rate=r_default,
                dividend_yield=q_default,
            )
            svi_fits.append(svi_res)
            if not svi_res.arbitrage.butterfly_arbitrage_free:
                butterfly_violations[t_val] = "; ".join(svi_res.arbitrage.warnings)

    # Cross-maturity calendar-spread arbitrage check in fixed log-forward moneyness k
    calendar_violations: list[CalendarViolation] = []
    if len(sorted_mats) >= 2:
        k_check = np.linspace(-0.45, 0.45, 37)
        slice_w_on_k: list[tuple[float, np.ndarray]] = []
        for t_val in sorted_mats:
            svi_match = next((sf for sf in svi_fits if math.isclose(sf.maturity_years, t_val)), None)
            if svi_match is not None:
                w_k = evaluate_raw_svi_variance(k_check, svi_match.params)
            else:
                # Map log-moneyness k back to strikes at t_val
                fwd_t = s * math.exp((r_default - q_default) * t_val)
                k_strikes = fwd_t * np.exp(k_check)
                slice_pts = valid_by_t[t_val]
                uniq_k = np.array(sorted({pt.strike for pt in slice_pts}), dtype=np.float64)
                uniq_iv = np.array(
                    [
                        np.mean([p.implied_volatility for p in slice_pts if p.strike == uk and p.implied_volatility])
                        for uk in uniq_k
                    ],
                    dtype=np.float64,
                )
                w_k, _ = _interpolate_smile_total_var(uniq_k, (uniq_iv**2) * t_val, k_strikes)
            slice_w_on_k.append((t_val, w_k))

        for i in range(len(slice_w_on_k) - 1):
            t1, w1 = slice_w_on_k[i]
            t2, w2 = slice_w_on_k[i + 1]
            diffs = w2 - w1
            min_idx = int(np.argmin(diffs))
            if float(diffs[min_idx]) < -1e-7:
                calendar_violations.append(
                    CalendarViolation(
                        t_short=t1,
                        t_long=t2,
                        log_moneyness=float(k_check[min_idx]),
                        variance_short=float(w1[min_idx]),
                        variance_long=float(w2[min_idx]),
                    )
                )

    overall_warnings: list[str] = []
    if rejected_count > 0:
        overall_warnings.append(
            f"{rejected_count} option quote(s) failed IV extraction or violated no-arbitrage bounds."
        )
    if calendar_violations:
        overall_warnings.append(
            f"Calendar-spread arbitrage detected across {len(calendar_violations)} maturity pair(s)."
        )
    if butterfly_violations:
        overall_warnings.append(
            f"Butterfly arbitrage detected in SVI fit for {len(butterfly_violations)} maturity slice(s)."
        )
    overall_warnings.extend(extrap_warnings)

    arb_report = SurfaceArbitrageReport(
        calendar_arbitrage_free=len(calendar_violations) == 0,
        calendar_violations=calendar_violations,
        butterfly_violations_by_maturity=butterfly_violations,
        extrapolation_warnings=extrap_warnings,
        overall_warnings=overall_warnings,
    )

    # Joint SSVI calibration across all valid maturity slices
    ssvi_fit: SsviFitResult | None = None
    ssvi_iv_grid: list[list[float]] | None = None
    if fit_joint_ssvi and len(sorted_mats) >= 2:
        ssvi_obs: list[tuple[float, float, float]] = []
        for t_val in sorted_mats:
            by_strike_t: dict[float, list[float]] = {}
            for pt in valid_by_t[t_val]:
                if pt.implied_volatility is not None:
                    by_strike_t.setdefault(pt.strike, []).append(pt.implied_volatility)
            for k_val, iv_list in sorted(by_strike_t.items()):
                ssvi_obs.append((t_val, k_val, float(np.mean(iv_list))))
        if len(ssvi_obs) >= 6:
            ssvi_fit = calibrate_joint_ssvi(
                observations=ssvi_obs,
                spot=s,
                rate=r_default,
                dividend_yield=q_default,
                enforce_sufficient_conditions=enforce_ssvi_constraints,
            )
            ssvi_iv_grid = []
            for t_val in sorted_mats:
                fwd_t = s * math.exp((r_default - q_default) * t_val)
                lm_grid = np.log(strikes_grid / fwd_t)
                th_t = ssvi_fit.params.atm_total_variances[t_val]
                w_grid = np.maximum(
                    evaluate_ssvi_total_variance(
                        lm_grid,
                        th_t,
                        ssvi_fit.params.rho,
                        ssvi_fit.params.eta,
                        ssvi_fit.params.gamma,
                    ),
                    1e-12,
                )
                ssvi_iv_grid.append([float(v) for v in np.sqrt(w_grid / t_val)])

    raw_svi_overall_rmse: float | None = None
    if svi_fits:
        all_raw_sq = [sp.iv_residual ** 2 for sf in svi_fits for sp in sf.points]
        if all_raw_sq:
            raw_svi_overall_rmse = float(math.sqrt(float(np.mean(all_raw_sq))))

    notes = [
        "Strike slices are interpolated in total implied variance w(K) = sigma^2 * T using shape-preserving PCHIP with flat boundary clamping.",
        "Raw SVI fits each maturity slice independently; Joint SSVI calibrates global (rho, eta, gamma) with {theta_T} across all maturities.",
        "Calendar arbitrage is evaluated in log-forward moneyness k = ln(K/F_T) requiring w(k, T_2) >= w(k, T_1).",
        "Butterfly arbitrage is evaluated via Gatheral's density positivity diagnostic g(k) >= 0.",
    ]

    return SurfaceBuildResult(
        spot=s,
        rate=r_default,
        dividend_yield=q_default,
        data_mode=data_mode,
        is_synthetic=is_synthetic,
        extracted_points=extracted,
        rejected_count=rejected_count,
        strikes_grid=[float(k) for k in strikes_grid],
        maturities_grid=sorted_mats,
        iv_grid=iv_grid,
        ssvi_iv_grid=ssvi_iv_grid,
        term_structure=term_structure,
        svi_fits=svi_fits,
        ssvi_fit=ssvi_fit,
        raw_svi_overall_rmse_iv=raw_svi_overall_rmse,
        arbitrage_report=arb_report,
        methodology_notes=notes,
    )


def evaluate_surface_point(
    surface: SurfaceBuildResult,
    query_strike: float,
    query_maturity: float,
) -> tuple[float, bool, str | None]:
    """Interpolate implied volatility at an arbitrary (strike, maturity) with extrapolation flag."""
    k_q = validate_finite("query_strike", query_strike)
    t_q = validate_finite("query_maturity", query_maturity)
    if k_q <= 0.0 or t_q <= 0.0:
        raise ValueError("query_strike and query_maturity must be strictly positive.")

    k_grid = np.array(surface.strikes_grid, dtype=np.float64)
    t_grid = np.array(surface.maturities_grid, dtype=np.float64)
    iv_mat = np.array(surface.iv_grid, dtype=np.float64)

    extrap = bool(k_q < k_grid[0] or k_q > k_grid[-1] or t_q < t_grid[0] or t_q > t_grid[-1])
    k_clamped = min(max(k_q, float(k_grid[0])), float(k_grid[-1]))

    # Interpolate total variance along strike for each maturity, then linearly in maturity
    slice_w = np.array(
        [(float(np.interp(k_clamped, k_grid, iv_mat[i])) ** 2) * t_grid[i] for i in range(len(t_grid))],
        dtype=np.float64,
    )
    if len(t_grid) == 1 or t_q <= t_grid[0]:
        iv_est = float(math.sqrt(slice_w[0] / t_grid[0]))
    elif t_q >= t_grid[-1]:
        iv_est = float(math.sqrt(slice_w[-1] / t_grid[-1]))
    else:
        w_interp = float(np.interp(t_q, t_grid, slice_w))
        iv_est = float(math.sqrt(max(w_interp, 1e-12) / t_q))

    warn = (
        f"Query ({k_q:.2f}, {t_q:.3f}y) lies outside observed grid "
        f"[{k_grid[0]:.2f}, {k_grid[-1]:.2f}] x [{t_grid[0]:.3f}y, {t_grid[-1]:.3f}y]; flat clamping applied."
        if extrap
        else None
    )
    return iv_est, extrap, warn


def generate_synthetic_surface_quotes(
    spot: float = 100.0,
    rate: float = 0.04,
    dividend_yield: float = 0.015,
    skew_slope: float = -0.18,
    curvature: float = 0.22,
    base_atm_vol: float = 0.22,
) -> list[SurfaceQuoteInput]:
    """
    Generate clearly synthetic option quotes from a parametric smile for IV surface demonstration.
    Never represents live market quotes.
    """
    strikes = [75.0, 82.5, 90.0, 95.0, 100.0, 105.0, 110.0, 117.5, 125.0]
    maturities = [0.15, 0.35, 0.75, 1.25]
    quotes: list[SurfaceQuoteInput] = []
    for t in maturities:
        fwd = spot * math.exp((rate - dividend_yield) * t)
        term_adj = base_atm_vol + 0.025 * (1.0 - math.exp(-t))
        for k in strikes:
            x = math.log(k / fwd)
            local_vol = max(0.06, term_adj + skew_slope * x / math.sqrt(max(t, 0.1)) + curvature * x * x)
            opt_type: OptionType = "put" if k < fwd else "call"
            theo_price = price_black_scholes(spot, k, t, rate, dividend_yield, local_vol, opt_type).price
            quotes.append(
                SurfaceQuoteInput(
                    strike=k,
                    maturity_years=t,
                    market_price=round(theo_price, 6),
                    option_type=opt_type,
                    rate=rate,
                    dividend_yield=dividend_yield,
                )
            )
    return quotes
