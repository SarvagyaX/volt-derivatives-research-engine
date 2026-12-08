import math
from dataclasses import dataclass

from scipy.special import ndtr

from app.services.pricing.validation import (
    OptionType,
    intrinsic_value,
    validate_contract_inputs,
    validate_option_type,
)


@dataclass(frozen=True)
class BlackScholesResult:
    """Exact dividend-adjusted Black-Scholes-Merton pricing output."""

    price: float
    option_type: OptionType
    d1: float | None
    d2: float | None
    nd1: float | None
    nd2: float | None
    discounted_spot: float
    discounted_strike: float
    intrinsic_value: float
    time_value: float
    boundary_case: str | None


def price_black_scholes(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    volatility: float,
    option_type: OptionType = "call",
) -> BlackScholesResult:
    """
    Price a European option using the dividend-adjusted Black-Scholes-Merton formula.

    C = S * exp(-qT) * N(d1) - K * exp(-rT) * N(d2)
    P = K * exp(-rT) * N(-d2) - S * exp(-qT) * N(-d1)
    """
    opt_type = validate_option_type(option_type)
    s, k, t, r, q, sigma = validate_contract_inputs(spot, strike, time_to_maturity, rate, dividend_yield, volatility)

    intrinsic = intrinsic_value(s, k, opt_type)

    # Expiry boundary condition: T == 0
    if t == 0.0:
        return BlackScholesResult(
            price=intrinsic,
            option_type=opt_type,
            d1=None,
            d2=None,
            nd1=None,
            nd2=None,
            discounted_spot=s,
            discounted_strike=k,
            intrinsic_value=intrinsic,
            time_value=0.0,
            boundary_case="at_expiry",
        )

    disc_spot = s * math.exp(-q * t)
    disc_strike = k * math.exp(-r * t)

    # Zero-volatility deterministic forward limit
    if sigma == 0.0:
        forward_diff = disc_spot - disc_strike
        price = max(forward_diff, 0.0) if opt_type == "call" else max(-forward_diff, 0.0)
        return BlackScholesResult(
            price=price,
            option_type=opt_type,
            d1=None,
            d2=None,
            nd1=None,
            nd2=None,
            discounted_spot=disc_spot,
            discounted_strike=disc_strike,
            intrinsic_value=intrinsic,
            time_value=price - intrinsic,
            boundary_case="zero_volatility",
        )

    vol_sqrt_t = sigma * math.sqrt(t)
    d1 = (math.log(s / k) + (r - q + 0.5 * sigma * sigma) * t) / vol_sqrt_t
    d2 = d1 - vol_sqrt_t

    n_d1 = float(ndtr(d1))
    n_d2 = float(ndtr(d2))

    if opt_type == "call":
        price = disc_spot * n_d1 - disc_strike * n_d2
    else:
        n_minus_d1 = float(ndtr(-d1))
        n_minus_d2 = float(ndtr(-d2))
        price = disc_strike * n_minus_d2 - disc_spot * n_minus_d1

    # Guard against tiny floating-point underflow below 0 for deep OTM options
    price = max(price, 0.0)

    return BlackScholesResult(
        price=price,
        option_type=opt_type,
        d1=d1,
        d2=d2,
        nd1=n_d1,
        nd2=n_d2,
        discounted_spot=disc_spot,
        discounted_strike=disc_strike,
        intrinsic_value=intrinsic,
        time_value=price - intrinsic,
        boundary_case=None,
    )
