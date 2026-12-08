import math
from dataclasses import dataclass

import numpy as np
from scipy.stats import norm

from app.services.portfolio.risk_engine import PortfolioPositionInput, analyze_portfolio_risk
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import validate_finite

MAX_VAR_SIMULATIONS = 100_000


@dataclass(frozen=True)
class VarMethodResult:
    """VaR and Expected Shortfall metrics for a single estimation method."""

    method: str
    var: float
    expected_shortfall: float
    mean_pnl: float
    std_pnl: float
    var_pct_of_abs_value: float | None
    notes: list[str]


@dataclass(frozen=True)
class LossHistogramBin:
    """Histogram bin of portfolio losses (positive = loss, negative = gain)."""

    loss_center: float
    count: int


@dataclass(frozen=True)
class BacktestDiagnostics:
    """Historical VaR backtesting exceedance count and coverage statistics."""

    observations_tested: int
    exceedance_count: int
    exceedance_rate: float
    expected_rate: float
    coverage_status: str
    caveat: str


@dataclass(frozen=True)
class PortfolioVarResult:
    """Historical, Parametric, and Monte Carlo VaR / Expected Shortfall analysis."""

    portfolio_value: float
    confidence_level: float
    horizon_days: int
    simulations: int
    seed: int
    underlyings_count: int
    historical: VarMethodResult | None
    parametric: VarMethodResult
    monte_carlo: VarMethodResult
    loss_histogram: list[LossHistogramBin]
    backtest: BacktestDiagnostics | None
    methodology_notes: list[str]


def _reprice_portfolio_under_spot_scales(
    positions: list[PortfolioPositionInput],
    scales_by_underlying: dict[str, np.ndarray],
    horizon_days: int,
) -> np.ndarray:
    """Vectorized nonlinear BSM repricing of all portfolio positions across scenario paths."""
    n_scen = len(next(iter(scales_by_underlying.values())))
    total_vals = np.zeros(n_scen, dtype=np.float64)
    dt_years = horizon_days / 365.0

    for pos in positions:
        sym = pos.underlying.strip().upper()
        scales = scales_by_underlying[sym]
        s_vec = np.maximum(pos.spot * scales, 1e-8)
        sign = 1.0 if pos.side == "long" else -1.0
        mult = sign * pos.quantity * pos.multiplier

        if pos.instrument_type == "stock":
            total_vals += mult * s_vec
            continue

        assert pos.strike is not None
        t_rem = max(pos.time_to_maturity - dt_years, 0.0)
        if t_rem == 0.0 or pos.volatility == 0.0:
            # Evaluate vectorized intrinsic or deterministic forward
            if t_rem == 0.0:
                if pos.instrument_type == "call":
                    total_vals += mult * np.maximum(s_vec - pos.strike, 0.0)
                else:
                    total_vals += mult * np.maximum(pos.strike - s_vec, 0.0)
            else:
                fwd_diff = s_vec * math.exp(-pos.dividend_yield * t_rem) - pos.strike * math.exp(-pos.rate * t_rem)
                if pos.instrument_type == "call":
                    total_vals += mult * np.maximum(fwd_diff, 0.0)
                else:
                    total_vals += mult * np.maximum(-fwd_diff, 0.0)
            continue

        # Vectorized BSM across all scenarios
        from scipy.special import ndtr

        vol_sqrt_t = pos.volatility * math.sqrt(t_rem)
        d1 = (
            np.log(s_vec / pos.strike) + (pos.rate - pos.dividend_yield + 0.5 * pos.volatility**2) * t_rem
        ) / vol_sqrt_t
        d2 = d1 - vol_sqrt_t
        disc_q = math.exp(-pos.dividend_yield * t_rem)
        disc_r = math.exp(-pos.rate * t_rem)
        if pos.instrument_type == "call":
            prices = s_vec * disc_q * ndtr(d1) - pos.strike * disc_r * ndtr(d2)
        else:
            prices = pos.strike * disc_r * ndtr(-d2) - s_vec * disc_q * ndtr(-d1)
        total_vals += mult * np.maximum(prices, 0.0)

    return total_vals


def _compute_empirical_var_es(losses: np.ndarray, confidence: float) -> tuple[float, float]:
    """
    Compute empirical Value at Risk and Expected Shortfall under loss-positive convention.

    VaR_alpha = quantile(losses, alpha)
    ES_alpha  = mean(losses[losses >= VaR_alpha])
    """
    var_val = float(np.quantile(losses, confidence))
    tail = losses[losses >= var_val]
    es_val = float(np.mean(tail)) if len(tail) > 0 else var_val
    return var_val, es_val


def calculate_portfolio_var_es(
    positions: list[PortfolioPositionInput],
    confidence_level: float = 0.95,
    horizon_days: int = 1,
    simulations: int = 10_000,
    seed: int = 42,
    historical_log_returns: dict[str, list[float]] | None = None,
    annual_factor_vol_override: dict[str, float] | None = None,
    correlation_matrix: list[list[float]] | None = None,
    annualization_factor: int = 252,
) -> PortfolioVarResult:
    """
    Compute Historical Simulation, Parametric (Delta-Normal), and Monte Carlo VaR / ES
    with loss-positive conventions and backtesting coverage diagnostics.
    """
    conf = validate_finite("confidence_level", confidence_level)
    if conf <= 0.5 or conf >= 0.9995:
        raise ValueError("confidence_level must lie in (0.5, 0.9995).")
    if not isinstance(horizon_days, int) or isinstance(horizon_days, bool) or horizon_days < 1 or horizon_days > 252:
        raise ValueError("horizon_days must be an integer between 1 and 252.")
    if (
        not isinstance(simulations, int)
        or isinstance(simulations, bool)
        or simulations < 500
        or simulations > MAX_VAR_SIMULATIONS
    ):
        raise ValueError(f"simulations must be between 500 and {MAX_VAR_SIMULATIONS}.")

    port = analyze_portfolio_risk(positions)
    base_val = port.total_value
    abs_base = abs(base_val) if abs(base_val) > 1e-9 else None
    underlyings = sorted({p.underlying.strip().upper() for p in positions})
    k_assets = len(underlyings)

    # Estimate asset annual volatilities & covariance
    asset_daily_mu: dict[str, float] = {}
    asset_daily_sigma: dict[str, float] = {}
    hist_aligned: np.ndarray | None = None

    if historical_log_returns:
        # Normalize keys
        norm_hist = {k.strip().upper(): v for k, v in historical_log_returns.items()}
        # Fallback if a single 'DEFAULT' or single-series key is supplied for a 1-asset portfolio
        if len(norm_hist) == 1 and k_assets == 1 and underlyings[0] not in norm_hist:
            only_series = next(iter(norm_hist.values()))
            norm_hist = {underlyings[0]: only_series}

        if all(u in norm_hist for u in underlyings):
            min_len = min(len(norm_hist[u]) for u in underlyings)
            if min_len < 10:
                raise ValueError("Historical log returns require at least 10 observations per underlying.")
            cols = [np.array(norm_hist[u][-min_len:], dtype=np.float64) for u in underlyings]
            hist_aligned = np.column_stack(cols)
            if np.any(~np.isfinite(hist_aligned)):
                raise ValueError("Historical log returns contain non-finite values.")
            for idx, u in enumerate(underlyings):
                asset_daily_mu[u] = float(np.mean(hist_aligned[:, idx]))
                asset_daily_sigma[u] = float(np.std(hist_aligned[:, idx], ddof=1))

    # Fill any asset without historical returns using position implied/input volatility
    for u in underlyings:
        if u not in asset_daily_sigma:
            if annual_factor_vol_override and u in annual_factor_vol_override:
                ann_v = validate_finite("annual_vol", annual_factor_vol_override[u])
            else:
                vols = [p.volatility for p in positions if p.underlying.strip().upper() == u and p.volatility > 0]
                ann_v = float(np.mean(vols)) if vols else 0.22
            asset_daily_sigma[u] = ann_v / math.sqrt(float(annualization_factor))
            asset_daily_mu[u] = 0.0

    # Build correlation matrix
    if k_assets == 1:
        corr = np.array([[1.0]], dtype=np.float64)
    elif correlation_matrix is not None:
        corr = np.array(correlation_matrix, dtype=np.float64)
        if corr.shape != (k_assets, k_assets):
            raise ValueError(f"correlation_matrix must have shape ({k_assets}, {k_assets}).")
        if not np.allclose(corr, corr.T, atol=1e-6):
            raise ValueError("correlation_matrix must be symmetric.")
    elif hist_aligned is not None and hist_aligned.shape[0] >= 10:
        corr = np.corrcoef(hist_aligned, rowvar=False)
        corr = np.nan_to_num(corr, nan=0.0)
        np.fill_diagonal(corr, 1.0)
    else:
        corr = np.eye(k_assets, dtype=np.float64)

    # Ensure positive semi-definiteness for Cholesky
    eigvals, eigvecs = np.linalg.eigh(corr)
    eigvals_clipped = np.maximum(eigvals, 1e-10)
    corr_psd = (eigvecs * eigvals_clipped) @ eigvecs.T
    d_inv = 1.0 / np.sqrt(np.diag(corr_psd))
    corr_psd = corr_psd * np.outer(d_inv, d_inv)
    chol = np.linalg.cholesky(corr_psd)

    # 1. Parametric Delta-Normal VaR & ES
    dollar_deltas = np.array(
        [next(b.dollar_delta for b in port.by_underlying if b.underlying == u) for u in underlyings],
        dtype=np.float64,
    )
    daily_vols_vec = np.array([asset_daily_sigma[u] for u in underlyings], dtype=np.float64)
    cov_daily = np.outer(daily_vols_vec, daily_vols_vec) * corr_psd
    pnl_var_daily = float(dollar_deltas @ cov_daily @ dollar_deltas)
    # Include theta carry over horizon_days
    theta_carry = port.aggregated_theta_daily * horizon_days
    pnl_std_h = math.sqrt(max(pnl_var_daily * horizon_days, 0.0))
    pnl_mean_h = theta_carry

    z_alpha = float(norm.ppf(conf))
    pdf_z = float(norm.pdf(z_alpha))
    param_var = pnl_std_h * z_alpha - pnl_mean_h
    param_es = pnl_std_h * (pdf_z / (1.0 - conf)) - pnl_mean_h
    parametric_res = VarMethodResult(
        method="parametric_delta_normal",
        var=param_var,
        expected_shortfall=param_es,
        mean_pnl=pnl_mean_h,
        std_pnl=pnl_std_h,
        var_pct_of_abs_value=(param_var / abs_base * 100.0) if abs_base else None,
        notes=[
            "Assumes normally distributed log returns and linear Delta approximation (ignores Gamma convexity).",
            f"Scales 1-day covariance by sqrt({horizon_days}) and includes linear Theta carry.",
        ],
    )

    # 2. Monte Carlo VaR & ES (full nonlinear BSM repricing)
    rng = np.random.default_rng(seed)
    z_ind = rng.standard_normal((simulations, k_assets))
    z_corr = z_ind @ chol.T
    scales_mc: dict[str, np.ndarray] = {}
    for idx, u in enumerate(underlyings):
        # Risk-factor simulation over horizon_days using asset volatility
        sig_h = asset_daily_sigma[u] * math.sqrt(float(horizon_days))
        mu_h = (asset_daily_mu[u] - 0.5 * asset_daily_sigma[u] ** 2) * horizon_days
        scales_mc[u] = np.exp(mu_h + sig_h * z_corr[:, idx])

    mc_vals = _reprice_portfolio_under_spot_scales(positions, scales_mc, horizon_days)
    mc_pnls = mc_vals - base_val
    mc_losses = -mc_pnls
    mc_var, mc_es = _compute_empirical_var_es(mc_losses, conf)
    mc_res = VarMethodResult(
        method="monte_carlo_full_repricing",
        var=mc_var,
        expected_shortfall=mc_es,
        mean_pnl=float(np.mean(mc_pnls)),
        std_pnl=float(np.std(mc_pnls, ddof=1)),
        var_pct_of_abs_value=(mc_var / abs_base * 100.0) if abs_base else None,
        notes=[
            f"Full nonlinear BSM repricing across {simulations} correlated GBM horizon draws (seed={seed}).",
            "Single-factor simulation used."
            if k_assets == 1
            else f"Correlated Cholesky simulation across {k_assets} underlyings.",
        ],
    )

    # Loss distribution histogram (from Monte Carlo losses, 30 bins)
    counts, edges = np.histogram(mc_losses, bins=30)
    histogram = [
        LossHistogramBin(loss_center=float(0.5 * (edges[i] + edges[i + 1])), count=int(counts[i]))
        for i in range(len(counts))
    ]

    # 3. Historical Simulation VaR & ES + Backtesting (when historical returns available)
    hist_res: VarMethodResult | None = None
    backtest: BacktestDiagnostics | None = None
    if hist_aligned is not None:
        if horizon_days == 1:
            h_returns = hist_aligned
        elif hist_aligned.shape[0] >= horizon_days + 15:
            # Overlapping rolling horizon sums of log returns
            csum = np.cumsum(hist_aligned, axis=0)
            h_returns = np.vstack([csum[horizon_days - 1 : horizon_days], csum[horizon_days:] - csum[:-horizon_days]])
        else:
            h_returns = hist_aligned * math.sqrt(float(horizon_days))

        scales_hist = {u: np.exp(h_returns[:, idx]) for idx, u in enumerate(underlyings)}
        hist_vals = _reprice_portfolio_under_spot_scales(positions, scales_hist, horizon_days)
        hist_pnls = hist_vals - base_val
        hist_losses = -hist_pnls
        h_var, h_es = _compute_empirical_var_es(hist_losses, conf)
        hist_res = VarMethodResult(
            method="historical_simulation",
            var=h_var,
            expected_shortfall=h_es,
            mean_pnl=float(np.mean(hist_pnls)),
            std_pnl=float(np.std(hist_pnls, ddof=1)),
            var_pct_of_abs_value=(h_var / abs_base * 100.0) if abs_base else None,
            notes=[
                f"Empirical {len(hist_losses)}-observation full nonlinear repricing across historical log-return shocks.",
                "Does not assume normality, but is bounded by historical sample size and regime coverage.",
            ],
        )

        # Backtesting: compare 1-day historical losses against 1-day Parametric & Historical VaR
        scales_1d = {u: np.exp(hist_aligned[:, idx]) for idx, u in enumerate(underlyings)}
        vals_1d = _reprice_portfolio_under_spot_scales(positions, scales_1d, 1)
        losses_1d = -(vals_1d - base_val)
        # Use strict exceedance against 1-day parametric VaR
        param_1d_var = math.sqrt(max(pnl_var_daily, 0.0)) * z_alpha - port.aggregated_theta_daily
        exceedances = int(np.sum(losses_1d > param_1d_var))
        n_obs = len(losses_1d)
        obs_rate = exceedances / n_obs
        exp_rate = 1.0 - conf
        # Binomial 95% acceptance band around expected exceedance count
        band = 1.96 * math.sqrt(exp_rate * (1.0 - exp_rate) / max(n_obs, 1))
        if abs(obs_rate - exp_rate) <= band:
            status = "within_expected_band"
        elif obs_rate > exp_rate + band:
            status = "under_predicting_risk"
        else:
            status = "over_conservative"

        backtest = BacktestDiagnostics(
            observations_tested=n_obs,
            exceedance_count=exceedances,
            exceedance_rate=obs_rate,
            expected_rate=exp_rate,
            coverage_status=status,
            caveat=(
                "In-sample exceedance count tests unconditional 1-day Parametric VaR coverage only; "
                "use the Rolling Out-of-Sample Backtest (Kupiec/Christoffersen) for look-ahead-free diagnostics."
            ),
        )

    methodology_notes = [
        "Sign convention: Loss is positive (L = -Delta_V), so positive VaR/ES indicate potential dollar loss.",
        "Expected Shortfall (CVaR) averages all tail losses >= VaR_alpha.",
        "Parametric VaR uses linear Delta-Normal approximation; Monte Carlo and Historical Simulation perform full nonlinear BSM repricing.",
    ]
    if k_assets == 1:
        methodology_notes.append(
            "Single-underlying portfolio: risk factor simulation uses a single underlying price factor."
        )

    _ = price_black_scholes
    return PortfolioVarResult(
        portfolio_value=base_val,
        confidence_level=conf,
        horizon_days=horizon_days,
        simulations=simulations,
        seed=seed,
        underlyings_count=k_assets,
        historical=hist_res,
        parametric=parametric_res,
        monte_carlo=mc_res,
        loss_histogram=histogram,
        backtest=backtest,
        methodology_notes=methodology_notes,
    )
