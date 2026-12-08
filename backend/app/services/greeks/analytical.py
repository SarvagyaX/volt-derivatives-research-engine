import math
from dataclasses import dataclass

import numpy as np
from scipy.special import ndtr

from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import (
    OptionType,
    validate_contract_inputs,
    validate_option_type,
)

NEAR_ZERO_VOL_THRESHOLD = 1e-12
DAYS_PER_YEAR = 365.0
SQRT_TWO_PI = math.sqrt(2.0 * math.pi)


@dataclass(frozen=True)
class GreeksResult:
    """Analytical dividend-adjusted Black-Scholes-Merton Greeks with explicit units."""

    option_type: OptionType
    delta: float
    gamma: float
    vega_per_1pct: float
    vega_per_unit: float
    theta_daily: float
    theta_annual: float
    rho_per_1pct: float
    rho_per_unit: float
    boundary_case: str | None
    conventions: dict[str, str]


@dataclass(frozen=True)
class NumericalGreeksResult:
    """Central finite-difference numerical Greeks for independent verification."""

    delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    theta_annual: float
    rho_per_1pct: float


@dataclass(frozen=True)
class GreekSensitivityPoint:
    """Single point on a Greek sensitivity curve."""

    x: float
    price: float
    delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    rho_per_1pct: float


GREEK_CONVENTIONS: dict[str, str] = {
    "delta": "Option price change per +1.00 unit move in underlying spot (dimensionless).",
    "gamma": "Delta change per +1.00 unit move in underlying spot (1 / spot unit).",
    "vega": "Option price change per +1 percentage-point (+0.01) increase in volatility.",
    "theta": "Reported both daily (annualized / 365) and annualized per calendar year.",
    "rho": "Option price change per +1 percentage-point (+0.01) increase in risk-free rate.",
}


def calculate_greeks(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "call",
) -> GreeksResult:
    """Calculate analytical dividend-adjusted BSM Greeks with safe boundary handling."""
    opt_type = validate_option_type(option_type)
    s, k, t, r, q, sigma = validate_contract_inputs(spot, strike, time_to_maturity, rate, dividend_yield, volatility)

    if t == 0.0:
        if opt_type == "call":
            delta = 1.0 if s > k else (0.5 if s == k else 0.0)
        else:
            delta = -1.0 if s < k else (-0.5 if s == k else 0.0)
        return GreeksResult(
            option_type=opt_type,
            delta=delta,
            gamma=0.0,
            vega_per_1pct=0.0,
            vega_per_unit=0.0,
            theta_daily=0.0,
            theta_annual=0.0,
            rho_per_1pct=0.0,
            rho_per_unit=0.0,
            boundary_case="at_expiry",
            conventions=GREEK_CONVENTIONS,
        )

    disc_q = math.exp(-q * t)
    disc_r = math.exp(-r * t)
    disc_spot = s * disc_q
    disc_strike = k * disc_r

    if sigma <= NEAR_ZERO_VOL_THRESHOLD:
        if disc_spot > disc_strike:
            n_d1, n_d2 = 1.0, 1.0
        elif disc_spot < disc_strike:
            n_d1, n_d2 = 0.0, 0.0
        else:
            n_d1, n_d2 = 0.5, 0.5

        if opt_type == "call":
            delta = disc_q * n_d1
            theta_annual = q * disc_spot * n_d1 - r * disc_strike * n_d2
            rho_unit = k * t * disc_r * n_d2
        else:
            delta = disc_q * (n_d1 - 1.0)
            theta_annual = r * disc_strike * (1.0 - n_d2) - q * disc_spot * (1.0 - n_d1)
            rho_unit = -k * t * disc_r * (1.0 - n_d2)

        return GreeksResult(
            option_type=opt_type,
            delta=delta,
            gamma=0.0,
            vega_per_1pct=0.0,
            vega_per_unit=0.0,
            theta_daily=theta_annual / DAYS_PER_YEAR,
            theta_annual=theta_annual,
            rho_per_1pct=0.01 * rho_unit,
            rho_per_unit=rho_unit,
            boundary_case="near_zero_volatility",
            conventions=GREEK_CONVENTIONS,
        )

    sqrt_t = math.sqrt(t)
    vol_sqrt_t = sigma * sqrt_t
    d1 = (math.log(s / k) + (r - q + 0.5 * sigma * sigma) * t) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t

    n_d1 = float(ndtr(d1))
    n_d2 = float(ndtr(d2))
    pdf_d1 = math.exp(-0.5 * d1 * d1) / SQRT_TWO_PI

    gamma = (disc_q * pdf_d1) / (s * vol_sqrt_t)
    vega_unit = s * disc_q * pdf_d1 * sqrt_t
    vega_1pct = 0.01 * vega_unit

    diffusion_theta = -(s * disc_q * pdf_d1 * sigma) / (2.0 * sqrt_t)

    if opt_type == "call":
        delta = disc_q * n_d1
        theta_annual = diffusion_theta - r * disc_strike * n_d2 + q * disc_spot * n_d1
        rho_unit = k * t * disc_r * n_d2
    else:
        n_minus_d1 = float(ndtr(-d1))
        n_minus_d2 = float(ndtr(-d2))
        delta = disc_q * (n_d1 - 1.0)
        theta_annual = diffusion_theta + r * disc_strike * n_minus_d2 - q * disc_spot * n_minus_d1
        rho_unit = -k * t * disc_r * n_minus_d2

    return GreeksResult(
        option_type=opt_type,
        delta=delta,
        gamma=gamma,
        vega_per_1pct=vega_1pct,
        vega_per_unit=vega_unit,
        theta_daily=theta_annual / DAYS_PER_YEAR,
        theta_annual=theta_annual,
        rho_per_1pct=0.01 * rho_unit,
        rho_per_unit=rho_unit,
        boundary_case=None,
        conventions=GREEK_CONVENTIONS,
    )


def calculate_numerical_greeks(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "call",
) -> NumericalGreeksResult:
    """Compute central finite-difference Greeks from BSM pricing for verification."""
    s, k, t, r, q, sigma = validate_contract_inputs(spot, strike, time_to_maturity, rate, dividend_yield, volatility)
    opt_type = validate_option_type(option_type)

    ds = max(1e-4 * s, 1e-4)
    dv = max(1e-5, 1e-4 * sigma) if sigma > 0 else 1e-5
    dr = 1e-5
    dt = min(1e-5, 0.25 * t) if t > 1e-6 else 0.0

    def p(s_: float = s, t_: float = t, r_: float = r, sig_: float = sigma) -> float:
        return price_black_scholes(s_, k, t_, r_, q, sig_, opt_type).price

    v0 = p()
    v_up = p(s_=s + ds)
    v_dn = p(s_=s - ds)
    delta = (v_up - v_dn) / (2.0 * ds)
    gamma = (v_up - 2.0 * v0 + v_dn) / (ds * ds)

    vega_unit = (p(sig_=sigma + dv) - p(sig_=sigma - dv)) / (2.0 * dv) if sigma > dv else (p(sig_=sigma + dv) - v0) / dv

    # Theta = -dV/dT
    theta_annual = -(p(t_=t + dt) - p(t_=t - dt)) / (2.0 * dt) if dt > 0.0 else 0.0

    rho_unit = (p(r_=r + dr) - p(r_=r - dr)) / (2.0 * dr)

    return NumericalGreeksResult(
        delta=delta,
        gamma=gamma,
        vega_per_1pct=0.01 * vega_unit,
        theta_daily=theta_annual / DAYS_PER_YEAR,
        theta_annual=theta_annual,
        rho_per_1pct=0.01 * rho_unit,
    )


def generate_greek_sensitivity_curve(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType,
    sweep_axis: str,
    min_value: float,
    max_value: float,
    points: int = 41,
) -> list[GreekSensitivityPoint]:
    """Evaluate option price and Greeks along a configurable parameter sweep."""
    if sweep_axis not in ("spot", "volatility", "time_to_maturity"):
        raise ValueError("sweep_axis must be 'spot', 'volatility', or 'time_to_maturity'.")
    if points < 2 or points > 200:
        raise ValueError("points must be between 2 and 200.")
    if min_value >= max_value:
        raise ValueError("min_value must be strictly less than max_value.")

    grid = np.linspace(min_value, max_value, points)
    curve: list[GreekSensitivityPoint] = []
    for val in grid:
        x_val = float(val)
        s = x_val if sweep_axis == "spot" else spot
        vol = x_val if sweep_axis == "volatility" else volatility
        t = x_val if sweep_axis == "time_to_maturity" else time_to_maturity

        price_res = price_black_scholes(s, strike, t, rate, dividend_yield, vol, option_type)
        g_res = calculate_greeks(s, strike, t, rate, dividend_yield, vol, option_type)
        curve.append(
            GreekSensitivityPoint(
                x=x_val,
                price=price_res.price,
                delta=g_res.delta,
                gamma=g_res.gamma,
                vega_per_1pct=g_res.vega_per_1pct,
                theta_daily=g_res.theta_daily,
                rho_per_1pct=g_res.rho_per_1pct,
            )
        )
    return curve
