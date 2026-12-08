import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
from scipy.stats import chi2, norm

from app.services.portfolio.risk_engine import PortfolioPositionInput, analyze_portfolio_risk
from app.services.pricing.validation import validate_finite
from app.services.risk.var_es import (
    _compute_empirical_var_es,
    _reprice_portfolio_under_spot_scales,
)

BacktestMethod = Literal["historical", "parametric", "monte_carlo"]


@dataclass(frozen=True)
class KupiecTestResult:
    """Kupiec (1995) Proportion of Failures (POF) unconditional coverage test."""

    observations: int
    exceptions: int
    expected_exceptions: float
    observed_rate: float
    expected_rate: float
    lr_uc: float
    p_value: float
    reject_at_5pct: bool
    interpretation: str


@dataclass(frozen=True)
class ChristoffersenTestResult:
    """Christoffersen (1998) Markov independence & conditional coverage tests."""

    n00: int
    n01: int
    n10: int
    n11: int
    pi0: float
    pi1: float
    pi_unconditional: float
    lr_ind: float
    p_value_ind: float
    reject_ind_at_5pct: bool
    lr_cc: float
    p_value_cc: float
    reject_cc_at_5pct: bool
    interpretation: str


@dataclass(frozen=True)
class EsBacktestDiagnostics:
    """Expected Shortfall tail-severity diagnostics on realized exception days."""

    exception_count: int
    mean_realized_exception_loss: float | None
    mean_predicted_es_on_exceptions: float | None
    realized_to_predicted_es_ratio: float | None
    acerbi_z2_statistic: float | None
    interpretation: str
    caveat: str


@dataclass(frozen=True)
class RollingBacktestPoint:
    """Single out-of-sample day t in the rolling VaR backtest."""

    index: int
    date: str
    realized_return: float
    realized_loss: float
    predicted_var: float
    predicted_es: float
    is_exception: bool
    rolling_exception_rate: float


@dataclass(frozen=True)
class RollingBacktestResult:
    """Complete look-ahead-free rolling VaR & Expected Shortfall backtest report."""

    method: BacktestMethod
    confidence_level: float
    lookback_window: int
    total_returns: int
    tested_observations: int
    portfolio_value: float
    kupiec: KupiecTestResult
    christoffersen: ChristoffersenTestResult
    es_diagnostics: EsBacktestDiagnostics
    timeline: list[RollingBacktestPoint]
    methodology_notes: list[str]


def _xlogx(n: int, p: float) -> float:
    if n == 0:
        return 0.0
    if p <= 0.0:
        return -1e18
    return n * math.log(p)


def compute_kupiec_pof(observations: int, exceptions: int, confidence_level: float) -> KupiecTestResult:
    """Kupiec unconditional coverage LR test: LR_uc ~ chi2(1)."""
    p = 1.0 - confidence_level
    n = observations
    x = exceptions
    expected_x = n * p
    p_hat = x / n

    ll_null = _xlogx(n - x, 1.0 - p) + _xlogx(x, p)
    ll_alt = _xlogx(n - x, 1.0 - p_hat) + _xlogx(x, p_hat)
    lr_uc = max(0.0, -2.0 * (ll_null - ll_alt))
    p_val = float(chi2.sf(lr_uc, df=1))
    reject = p_val < 0.05

    if not reject:
        interp = (
            f"Unconditional coverage is consistent with {(1 - confidence_level):.1%} expected exception rate "
            f"(p={p_val:.4f} >= 0.05)."
        )
    elif p_hat > p:
        interp = (
            f"Exception rate ({p_hat:.2%}) significantly exceeds expected {p:.2%} "
            f"(p={p_val:.4f} < 0.05); model may understate risk."
        )
    else:
        interp = (
            f"Exception rate ({p_hat:.2%}) is significantly below expected {p:.2%} "
            f"(p={p_val:.4f} < 0.05); model appears conservative."
        )

    return KupiecTestResult(
        observations=n,
        exceptions=x,
        expected_exceptions=expected_x,
        observed_rate=p_hat,
        expected_rate=p,
        lr_uc=lr_uc,
        p_value=p_val,
        reject_at_5pct=reject,
        interpretation=interp,
    )


def compute_christoffersen_tests(
    exceptions_series: list[bool], lr_uc: float
) -> ChristoffersenTestResult:
    """Christoffersen (1998) Markov independence and combined conditional coverage tests."""
    n00 = n01 = n10 = n11 = 0
    for i in range(1, len(exceptions_series)):
        prev_e = exceptions_series[i - 1]
        curr_e = exceptions_series[i]
        if not prev_e and not curr_e:
            n00 += 1
        elif not prev_e and curr_e:
            n01 += 1
        elif prev_e and not curr_e:
            n10 += 1
        else:
            n11 += 1

    pi0 = (n01 / (n00 + n01)) if (n00 + n01) > 0 else 0.0
    pi1 = (n11 / (n10 + n11)) if (n10 + n11) > 0 else 0.0
    total_trans = n00 + n01 + n10 + n11
    pi_all = ((n01 + n11) / total_trans) if total_trans > 0 else 0.0

    ll_ind_null = _xlogx(n00 + n10, 1.0 - pi_all) + _xlogx(n01 + n11, pi_all)
    ll_ind_alt = (
        _xlogx(n00, 1.0 - pi0)
        + _xlogx(n01, pi0)
        + _xlogx(n10, 1.0 - pi1)
        + _xlogx(n11, pi1)
    )
    lr_ind = max(0.0, -2.0 * (ll_ind_null - ll_ind_alt))
    p_ind = float(chi2.sf(lr_ind, df=1))
    reject_ind = p_ind < 0.05

    lr_cc = max(0.0, lr_uc + lr_ind)
    p_cc = float(chi2.sf(lr_cc, df=2))
    reject_cc = p_cc < 0.05

    if total_trans < 20 or (n01 + n11) == 0:
        interp = (
            "Too few exceptions to draw strong Markov clustering conclusions; "
            f"LR_ind={lr_ind:.3f} (p={p_ind:.4f}), LR_cc={lr_cc:.3f} (p={p_cc:.4f})."
        )
    elif reject_ind:
        interp = (
            f"Significant exception clustering detected (pi1={pi1:.2%} vs pi0={pi0:.2%}, "
            f"p_ind={p_ind:.4f}); volatility clustering violates constant-risk independence."
        )
    elif reject_cc:
        interp = (
            f"Combined conditional coverage rejected (LR_cc={lr_cc:.3f}, p={p_cc:.4f}), "
            "primarily driven by unconditional coverage mismatch."
        )
    else:
        interp = (
            f"No significant exception clustering or conditional coverage rejection at 5% "
            f"(p_ind={p_ind:.4f}, p_cc={p_cc:.4f})."
        )

    return ChristoffersenTestResult(
        n00=n00,
        n01=n01,
        n10=n10,
        n11=n11,
        pi0=pi0,
        pi1=pi1,
        pi_unconditional=pi_all,
        lr_ind=lr_ind,
        p_value_ind=p_ind,
        reject_ind_at_5pct=reject_ind,
        lr_cc=lr_cc,
        p_value_cc=p_cc,
        reject_cc_at_5pct=reject_cc,
        interpretation=interp,
    )


def run_rolling_var_backtest(
    positions: list[PortfolioPositionInput],
    log_returns: list[float],
    dates: list[str] | None = None,
    confidence_level: float = 0.95,
    lookback_window: int = 60,
    method: BacktestMethod = "historical",
    mc_simulations: int = 2000,
    seed: int = 42,
) -> RollingBacktestResult:
    """
    Execute a strictly look-ahead-free rolling 1-day VaR and Expected Shortfall backtest.

    For each day t in [lookback_window, N - 1]:
      - Predict VaR_t and ES_t using ONLY returns[t - lookback_window : t].
      - Evaluate realized portfolio loss L_t using day t return r_t via nonlinear BSM repricing.
    """
    conf = validate_finite("confidence_level", confidence_level)
    if conf <= 0.5 or conf >= 0.999:
        raise ValueError("confidence_level must lie in (0.5, 0.999).")
    if lookback_window < 20 or lookback_window > 1000:
        raise ValueError("lookback_window must be between 20 and 1000.")
    if method not in ("historical", "parametric", "monte_carlo"):
        raise ValueError(f"Unsupported backtest method: {method!r}.")

    rets = np.array([validate_finite("log_return", r) for r in log_returns], dtype=np.float64)
    n_total = len(rets)
    if n_total < lookback_window + 10:
        raise ValueError(
            f"Need at least lookback_window + 10 ({lookback_window + 10}) log returns for rolling backtesting (got {n_total})."
        )

    obs_dates = dates if (dates and len(dates) == n_total) else [f"t+{i}" for i in range(n_total)]
    port = analyze_portfolio_risk(positions)
    base_val = port.total_value
    underlyings = sorted({p.underlying.strip().upper() for p in positions})
    if len(underlyings) > 1:
        raise ValueError(
            "Single-series rolling VaR backtest requires all portfolio positions to share one underlying."
        )
    und = underlyings[0]

    # Precompute realized 1-day nonlinear portfolio loss for every day t in [lookback_window .. n_total-1]
    eval_rets = rets[lookback_window:]
    scales_realized = {und: np.exp(eval_rets)}
    vals_realized = _reprice_portfolio_under_spot_scales(positions, scales_realized, horizon_days=1)
    realized_losses = -(vals_realized - base_val)

    z_alpha = float(norm.ppf(conf))
    pdf_z = float(norm.pdf(z_alpha))
    dollar_delta = port.aggregated_dollar_delta
    theta_1d = port.aggregated_theta_daily

    timeline: list[RollingBacktestPoint] = []
    exceptions_flags: list[bool] = []
    exc_losses: list[float] = []
    exc_pred_es: list[float] = []
    z2_terms: list[float] = []
    p_tail = 1.0 - conf

    rng = np.random.default_rng(seed)

    for step_idx, t in enumerate(range(lookback_window, n_total)):
        # Strictly past window: never includes index t or future observations
        window_rets = rets[t - lookback_window : t]

        if method == "parametric":
            sig_w = float(np.std(window_rets, ddof=1))
            std_pnl = abs(dollar_delta) * sig_w
            var_t = std_pnl * z_alpha - theta_1d
            es_t = std_pnl * (pdf_z / p_tail) - theta_1d
        elif method == "historical":
            scales_w = {und: np.exp(window_rets)}
            vals_w = _reprice_portfolio_under_spot_scales(positions, scales_w, horizon_days=1)
            losses_w = -(vals_w - base_val)
            var_t, es_t = _compute_empirical_var_es(losses_w, conf)
        else:
            mu_w = float(np.mean(window_rets))
            sig_w = float(np.std(window_rets, ddof=1))
            z_draws = rng.standard_normal(mc_simulations)
            sim_scales = {und: np.exp(mu_w + sig_w * z_draws)}
            vals_mc = _reprice_portfolio_under_spot_scales(positions, sim_scales, horizon_days=1)
            losses_mc = -(vals_mc - base_val)
            var_t, es_t = _compute_empirical_var_es(losses_mc, conf)

        loss_t = float(realized_losses[step_idx])
        is_exc = loss_t > var_t
        exceptions_flags.append(is_exc)
        if is_exc:
            exc_losses.append(loss_t)
            exc_pred_es.append(es_t)
            if abs(es_t) > 1e-9:
                z2_terms.append(loss_t / es_t)
        roll_rate = sum(exceptions_flags) / len(exceptions_flags)

        timeline.append(
            RollingBacktestPoint(
                index=step_idx,
                date=obs_dates[t],
                realized_return=float(rets[t]),
                realized_loss=loss_t,
                predicted_var=float(var_t),
                predicted_es=float(es_t),
                is_exception=is_exc,
                rolling_exception_rate=roll_rate,
            )
        )

    n_tested = len(timeline)
    n_exc = sum(exceptions_flags)
    kupiec = compute_kupiec_pof(n_tested, n_exc, conf)
    christoffersen = compute_christoffersen_tests(exceptions_flags, kupiec.lr_uc)

    if n_exc > 0:
        mean_real = float(np.mean(exc_losses))
        mean_pred = float(np.mean(exc_pred_es))
        ratio = (mean_real / mean_pred) if abs(mean_pred) > 1e-9 else None
        # Acerbi-Szekely Z2 = 1 - sum(L_t * I_t / ES_t) / (N * (1 - alpha)) -> centered at 0; negative implies ES under-prediction
        acerbi_z2 = (
            float(1.0 - sum(z2_terms) / (n_tested * p_tail))
            if len(z2_terms) == n_exc
            else None
        )
        es_interp = (
            f"Across {n_exc} exception(s), mean realized loss was {mean_real:.2f} vs mean predicted ES {mean_pred:.2f} "
            f"(ratio={ratio:.2f})."
            if ratio is not None
            else f"Across {n_exc} exception(s), mean realized loss was {mean_real:.2f}."
        )
    else:
        mean_real = None
        mean_pred = None
        ratio = None
        acerbi_z2 = 1.0
        es_interp = "Zero VaR exceptions occurred in the backtest window; ES tail ratio is undefined."

    es_diag = EsBacktestDiagnostics(
        exception_count=n_exc,
        mean_realized_exception_loss=mean_real,
        mean_predicted_es_on_exceptions=mean_pred,
        realized_to_predicted_es_ratio=ratio,
        acerbi_z2_statistic=acerbi_z2,
        interpretation=es_interp,
        caveat=(
            "Small-sample ES diagnostics have low statistical power when exception counts are small (< 10). "
            "A passed test does not prove a risk model is correct, and a failed test does not automatically render it unusable."
        ),
    )

    notes = [
        f"Strict look-ahead-free rolling estimation: day t VaR/ES uses only returns[t-{lookback_window} : t].",
        "Passing Kupiec/Christoffersen tests does not prove a model captures extreme tail events; failing a test highlights regime mismatch or volatility clustering.",
    ]

    return RollingBacktestResult(
        method=method,
        confidence_level=conf,
        lookback_window=lookback_window,
        total_returns=n_total,
        tested_observations=n_tested,
        portfolio_value=base_val,
        kupiec=kupiec,
        christoffersen=christoffersen,
        es_diagnostics=es_diag,
        timeline=timeline,
        methodology_notes=notes,
    )
