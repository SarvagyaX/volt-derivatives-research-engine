from dataclasses import dataclass
from typing import Literal

import numpy as np

from app.services.greeks.analytical import calculate_greeks
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import validate_finite

PortfolioInstrument = Literal["call", "put", "stock"]
PositionSide = Literal["long", "short"]


@dataclass(frozen=True)
class PortfolioPositionInput:
    """Single option or stock position in a derivatives portfolio."""

    position_id: str
    underlying: str
    instrument_type: PortfolioInstrument
    side: PositionSide
    quantity: float
    multiplier: float
    spot: float
    strike: float | None = None
    time_to_maturity: float = 0.0
    volatility: float = 0.25
    rate: float = 0.05
    dividend_yield: float = 0.0
    entry_price: float | None = None

    def validate(self) -> None:
        if not self.position_id.strip():
            raise ValueError("position_id cannot be empty.")
        if not self.underlying.strip():
            raise ValueError("underlying identifier cannot be empty.")
        if self.instrument_type not in ("call", "put", "stock"):
            raise ValueError(f"Invalid instrument_type: {self.instrument_type!r}.")
        if self.side not in ("long", "short"):
            raise ValueError(f"Invalid side: {self.side!r}.")

        q = validate_finite("quantity", self.quantity)
        m = validate_finite("multiplier", self.multiplier)
        s = validate_finite("spot", self.spot)
        t = validate_finite("time_to_maturity", self.time_to_maturity)
        vol = validate_finite("volatility", self.volatility)
        r = validate_finite("rate", self.rate)
        div = validate_finite("dividend_yield", self.dividend_yield)

        if q <= 0.0 or m <= 0.0 or s <= 0.0:
            raise ValueError("quantity, multiplier, and spot must be strictly positive.")
        if t < 0.0 or vol < 0.0:
            raise ValueError("time_to_maturity and volatility must be non-negative.")
        if not (-0.5 <= r <= 1.0) or not (-0.5 <= div <= 1.0):
            raise ValueError("rate and dividend_yield must lie in [-0.5, 1.0].")

        if self.instrument_type in ("call", "put"):
            if self.strike is None:
                raise ValueError(f"Position {self.position_id}: option positions require a strike.")
            k = validate_finite("strike", self.strike)
            if k <= 0.0:
                raise ValueError(f"Position {self.position_id}: strike must be strictly positive.")
        if self.entry_price is not None:
            ep = validate_finite("entry_price", self.entry_price)
            if ep < 0.0:
                raise ValueError(f"Position {self.position_id}: entry_price cannot be negative.")


@dataclass(frozen=True)
class PositionValuation:
    """Position-level valuation and scaled Greeks."""

    position_id: str
    underlying: str
    instrument_type: PortfolioInstrument
    side: PositionSide
    quantity: float
    multiplier: float
    unit_price: float
    market_value: float
    unrealized_pnl: float | None
    delta: float
    dollar_delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    rho_per_1pct: float
    value_share_abs_pct: float


@dataclass(frozen=True)
class UnderlyingExposure:
    """Exposure bucket grouped by underlying symbol so incompatible exposures are not conflated."""

    underlying: str
    spot: float
    position_count: int
    market_value: float
    delta: float
    dollar_delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    rho_per_1pct: float


@dataclass(frozen=True)
class ScenarioShockInput:
    """Market shock parameters for before-and-after portfolio scenario analysis."""

    spot_shock_pct: float = 0.0
    vol_shock_pts: float = 0.0
    rate_shock_pts: float = 0.0
    div_shock_pts: float = 0.0
    days_decay: float = 0.0


@dataclass(frozen=True)
class ScenarioComparisonResult:
    """Before-and-after portfolio valuation and Greeks under a defined market shock."""

    base_value: float
    shocked_value: float
    scenario_pnl: float
    taylor_estimate_pnl: float
    base_delta: float
    shocked_delta: float
    base_gamma: float
    shocked_gamma: float
    base_vega_per_1pct: float
    shocked_vega_per_1pct: float
    base_theta_daily: float
    shocked_theta_daily: float
    base_rho_per_1pct: float
    shocked_rho_per_1pct: float


@dataclass(frozen=True)
class SpotCurvePoint:
    """Portfolio valuation, scenario P/L, and expiration P/L vs spot shock percentage."""

    spot_shock_pct: float
    reference_spot: float
    theoretical_value: float
    scenario_pnl: float
    expiration_payoff_pnl: float


@dataclass(frozen=True)
class VolatilityCurvePoint:
    """Portfolio theoretical valuation vs volatility shift (percentage points)."""

    vol_shift_pts: float
    portfolio_value: float
    pnl_vs_base: float


@dataclass(frozen=True)
class StressMatrixCell:
    """Single cell in a 2D spot-shock x volatility-shock portfolio P/L grid."""

    spot_shock_pct: float
    vol_shift_pts: float
    portfolio_value: float
    pnl_vs_base: float


@dataclass(frozen=True)
class PortfolioAnalysisResult:
    """Complete portfolio valuation, aggregated Greeks, scenario analysis, and stress surfaces."""

    total_value: float
    total_unrealized_pnl: float | None
    has_multiple_underlyings: bool
    has_mixed_maturities: bool
    aggregated_delta: float | None
    aggregated_dollar_delta: float
    aggregated_gamma: float | None
    aggregated_vega_per_1pct: float
    aggregated_theta_daily: float
    aggregated_rho_per_1pct: float
    positions: list[PositionValuation]
    by_underlying: list[UnderlyingExposure]
    scenario: ScenarioComparisonResult | None
    spot_curve: list[SpotCurvePoint]
    volatility_curve: list[VolatilityCurvePoint]
    stress_matrix_spot_pcts: list[float]
    stress_matrix_vol_pts: list[float]
    stress_matrix: list[list[float]]
    warnings: list[str]
    notes: list[str]


def _evaluate_position(
    pos: PortfolioPositionInput,
    spot_scale: float = 1.0,
    vol_shift: float = 0.0,
    rate_shift: float = 0.0,
    div_shift: float = 0.0,
    days_decay: float = 0.0,
) -> tuple[float, float, float, float, float, float, float, float]:
    """
    Evaluate one position under optional market shocks.

    Returns (unit_price, market_value, delta, dollar_delta, gamma, vega_1pct, theta_daily, rho_1pct).
    """
    sign = 1.0 if pos.side == "long" else -1.0
    scale = sign * pos.quantity * pos.multiplier
    s = max(pos.spot * spot_scale, 1e-6)

    if pos.instrument_type == "stock":
        unit_p = s
        mkt_val = scale * unit_p
        delta = scale
        dollar_delta = mkt_val
        return unit_p, mkt_val, delta, dollar_delta, 0.0, 0.0, 0.0, 0.0

    assert pos.strike is not None
    t = max(pos.time_to_maturity - days_decay / 365.0, 0.0)
    vol = max(pos.volatility + vol_shift, 0.0)
    r = min(max(pos.rate + rate_shift, -0.5), 1.0)
    q = min(max(pos.dividend_yield + div_shift, -0.5), 1.0)

    bsm = price_black_scholes(s, pos.strike, t, r, q, vol, pos.instrument_type)
    g = calculate_greeks(s, pos.strike, t, r, q, vol, pos.instrument_type)

    unit_p = bsm.price
    mkt_val = scale * unit_p
    delta = scale * g.delta
    dollar_delta = delta * s
    gamma = scale * g.gamma
    vega_1pct = scale * g.vega_per_1pct
    theta_daily = scale * g.theta_daily
    rho_1pct = scale * g.rho_per_1pct
    return unit_p, mkt_val, delta, dollar_delta, gamma, vega_1pct, theta_daily, rho_1pct


def _expiration_position_value(pos: PortfolioPositionInput, spot_scale: float) -> float:
    sign = 1.0 if pos.side == "long" else -1.0
    scale = sign * pos.quantity * pos.multiplier
    s = max(pos.spot * spot_scale, 0.0)
    if pos.instrument_type == "stock":
        return scale * s
    assert pos.strike is not None
    if pos.instrument_type == "call":
        return scale * max(s - pos.strike, 0.0)
    return scale * max(pos.strike - s, 0.0)


def analyze_portfolio_risk(
    positions: list[PortfolioPositionInput],
    scenario_shock: ScenarioShockInput | None = None,
) -> PortfolioAnalysisResult:
    """
    Value a multi-position option/stock portfolio, aggregate Greeks cleanly by underlying,
    run scenario shocks, and construct spot/vol stress curves and heatmaps.
    """
    if not positions:
        raise ValueError("Portfolio must contain at least one position.")
    for p in positions:
        p.validate()

    underlyings = sorted({p.underlying.strip().upper() for p in positions})
    has_multiple_underlyings = len(underlyings) > 1
    option_mats = {round(p.time_to_maturity, 6) for p in positions if p.instrument_type != "stock"}
    has_mixed_maturities = len(option_mats) > 1

    raw_vals: list[tuple[PortfolioPositionInput, tuple[float, float, float, float, float, float, float, float]]] = []
    for p in positions:
        res = _evaluate_position(p)
        raw_vals.append((p, res))

    total_abs_val = sum(abs(r[1]) for _, r in raw_vals)
    pos_valuations: list[PositionValuation] = []
    unrealized_values: list[float] = []

    by_und_acc: dict[str, dict[str, float | int]] = {}

    for p, (unit_p, mkt_val, delta, d_delta, gamma, vega, theta, rho) in raw_vals:
        sign = 1.0 if p.side == "long" else -1.0
        scale = sign * p.quantity * p.multiplier
        unrealized = scale * (unit_p - p.entry_price) if p.entry_price is not None else None
        if unrealized is not None:
            unrealized_values.append(unrealized)

        share_pct = (abs(mkt_val) / total_abs_val * 100.0) if total_abs_val > 1e-12 else 0.0
        pos_valuations.append(
            PositionValuation(
                position_id=p.position_id,
                underlying=p.underlying.strip().upper(),
                instrument_type=p.instrument_type,
                side=p.side,
                quantity=p.quantity,
                multiplier=p.multiplier,
                unit_price=unit_p,
                market_value=mkt_val,
                unrealized_pnl=unrealized,
                delta=delta,
                dollar_delta=d_delta,
                gamma=gamma,
                vega_per_1pct=vega,
                theta_daily=theta,
                rho_per_1pct=rho,
                value_share_abs_pct=share_pct,
            )
        )

        sym = p.underlying.strip().upper()
        if sym not in by_und_acc:
            by_und_acc[sym] = {
                "spot": p.spot,
                "count": 0,
                "mkt_val": 0.0,
                "delta": 0.0,
                "dollar_delta": 0.0,
                "gamma": 0.0,
                "vega": 0.0,
                "theta": 0.0,
                "rho": 0.0,
            }
        acc = by_und_acc[sym]
        acc["count"] = int(acc["count"]) + 1
        acc["mkt_val"] = float(acc["mkt_val"]) + mkt_val
        acc["delta"] = float(acc["delta"]) + delta
        acc["dollar_delta"] = float(acc["dollar_delta"]) + d_delta
        acc["gamma"] = float(acc["gamma"]) + gamma
        acc["vega"] = float(acc["vega"]) + vega
        acc["theta"] = float(acc["theta"]) + theta
        acc["rho"] = float(acc["rho"]) + rho

    by_underlying = [
        UnderlyingExposure(
            underlying=sym,
            spot=float(vals["spot"]),
            position_count=int(vals["count"]),
            market_value=float(vals["mkt_val"]),
            delta=float(vals["delta"]),
            dollar_delta=float(vals["dollar_delta"]),
            gamma=float(vals["gamma"]),
            vega_per_1pct=float(vals["vega"]),
            theta_daily=float(vals["theta"]),
            rho_per_1pct=float(vals["rho"]),
        )
        for sym, vals in sorted(by_und_acc.items())
    ]

    total_value = sum(pv.market_value for pv in pos_valuations)
    total_unrealized = sum(unrealized_values) if len(unrealized_values) == len(positions) else None
    agg_dollar_delta = sum(pv.dollar_delta for pv in pos_valuations)
    agg_vega = sum(pv.vega_per_1pct for pv in pos_valuations)
    agg_theta = sum(pv.theta_daily for pv in pos_valuations)
    agg_rho = sum(pv.rho_per_1pct for pv in pos_valuations)

    # Only aggregate raw share Delta and Gamma when all positions share the same underlying
    agg_delta = sum(pv.delta for pv in pos_valuations) if not has_multiple_underlyings else None
    agg_gamma = sum(pv.gamma for pv in pos_valuations) if not has_multiple_underlyings else None

    # Scenario shock evaluation
    scenario_res: ScenarioComparisonResult | None = None
    if scenario_shock is not None:
        s_scale = 1.0 + scenario_shock.spot_shock_pct
        if s_scale <= 0.0:
            raise ValueError("spot_shock_pct cannot reduce spot to <= 0 (-100%).")
        shocked_vals = [
            _evaluate_position(
                p,
                spot_scale=s_scale,
                vol_shift=scenario_shock.vol_shock_pts,
                rate_shift=scenario_shock.rate_shock_pts,
                div_shift=scenario_shock.div_shock_pts,
                days_decay=scenario_shock.days_decay,
            )
            for p in positions
        ]
        shocked_value = sum(r[1] for r in shocked_vals)
        shocked_delta = sum(r[2] for r in shocked_vals)
        shocked_gamma = sum(r[4] for r in shocked_vals)
        shocked_vega = sum(r[5] for r in shocked_vals)
        shocked_theta = sum(r[6] for r in shocked_vals)
        shocked_rho = sum(r[7] for r in shocked_vals)

        # Second-order Taylor approximation summed per position
        taylor_pnl = 0.0
        for p, (_, _, d_p, _, g_p, v_p, th_p, rh_p) in raw_vals:
            ds = p.spot * scenario_shock.spot_shock_pct
            d_vol_pct = scenario_shock.vol_shock_pts * 100.0
            d_rate_pct = scenario_shock.rate_shock_pts * 100.0
            taylor_pnl += (
                d_p * ds + 0.5 * g_p * ds * ds + v_p * d_vol_pct + th_p * scenario_shock.days_decay + rh_p * d_rate_pct
            )

        scenario_res = ScenarioComparisonResult(
            base_value=total_value,
            shocked_value=shocked_value,
            scenario_pnl=shocked_value - total_value,
            taylor_estimate_pnl=taylor_pnl,
            base_delta=sum(pv.delta for pv in pos_valuations),
            shocked_delta=shocked_delta,
            base_gamma=sum(pv.gamma for pv in pos_valuations),
            shocked_gamma=shocked_gamma,
            base_vega_per_1pct=agg_vega,
            shocked_vega_per_1pct=shocked_vega,
            base_theta_daily=agg_theta,
            shocked_theta_daily=shocked_theta,
            base_rho_per_1pct=agg_rho,
            shocked_rho_per_1pct=shocked_rho,
        )

    # Spot curve across [-30%, +30%] parallel percentage shock
    ref_spot = by_underlying[0].spot
    spot_shocks = np.linspace(-0.30, 0.30, 31)
    spot_curve: list[SpotCurvePoint] = []
    for sh in spot_shocks:
        scale_f = float(1.0 + sh)
        theo_v = sum(_evaluate_position(p, spot_scale=scale_f)[1] for p in positions)
        exp_v = sum(_expiration_position_value(p, scale_f) for p in positions)
        spot_curve.append(
            SpotCurvePoint(
                spot_shock_pct=float(sh * 100.0),
                reference_spot=ref_spot * scale_f,
                theoretical_value=theo_v,
                scenario_pnl=theo_v - total_value,
                expiration_payoff_pnl=exp_v - total_value,
            )
        )

    # Volatility curve across [-15, +15] percentage points
    vol_shifts = np.linspace(-0.15, 0.15, 25)
    vol_curve: list[VolatilityCurvePoint] = []
    for vs in vol_shifts:
        v_val = sum(_evaluate_position(p, vol_shift=float(vs))[1] for p in positions)
        vol_curve.append(
            VolatilityCurvePoint(
                vol_shift_pts=float(vs * 100.0),
                portfolio_value=v_val,
                pnl_vs_base=v_val - total_value,
            )
        )

    # 2D Spot-Volatility Stress Matrix (7 spot shocks x 5 vol shifts)
    mat_spot_shocks = [-0.20, -0.10, -0.05, 0.0, 0.05, 0.10, 0.20]
    mat_vol_shifts = [-0.10, -0.05, 0.0, 0.05, 0.10]
    stress_matrix: list[list[float]] = []
    for vs in mat_vol_shifts:
        row: list[float] = []
        for ss in mat_spot_shocks:
            val_cell = sum(_evaluate_position(p, spot_scale=1.0 + ss, vol_shift=vs)[1] for p in positions)
            row.append(round(val_cell - total_value, 4))
        stress_matrix.append(row)

    warnings: list[str] = []
    if has_multiple_underlyings:
        warnings.append(
            "Portfolio contains multiple distinct underlyings ("
            + ", ".join(underlyings)
            + "). Raw share Delta/Gamma are omitted at the aggregate level and reported per underlying; "
            "curves/matrices apply uniform parallel percentage shocks."
        )
    if has_mixed_maturities:
        warnings.append(
            "Portfolio holds options with mixed maturities; expiration P/L curves evaluate each contract's terminal payoff jointly rather than at a single calendar date."
        )

    notes = [
        "All option positions are valued using dividend-adjusted Black-Scholes-Merton.",
        "Greek units match Phase 1: Vega per +1% pt vol, Rho per +1% pt rate, Theta per calendar day.",
        "Scenario P/L uses full nonlinear BSM repricing; Taylor estimate shows Delta-Gamma-Vega-Theta-Rho approximation.",
    ]

    return PortfolioAnalysisResult(
        total_value=total_value,
        total_unrealized_pnl=total_unrealized,
        has_multiple_underlyings=has_multiple_underlyings,
        has_mixed_maturities=has_mixed_maturities,
        aggregated_delta=agg_delta,
        aggregated_dollar_delta=agg_dollar_delta,
        aggregated_gamma=agg_gamma,
        aggregated_vega_per_1pct=agg_vega,
        aggregated_theta_daily=agg_theta,
        aggregated_rho_per_1pct=agg_rho,
        positions=pos_valuations,
        by_underlying=by_underlying,
        scenario=scenario_res,
        spot_curve=spot_curve,
        volatility_curve=vol_curve,
        stress_matrix_spot_pcts=[round(s * 100.0, 1) for s in mat_spot_shocks],
        stress_matrix_vol_pts=[round(v * 100.0, 1) for v in mat_vol_shifts],
        stress_matrix=stress_matrix,
        warnings=warnings,
        notes=notes,
    )
