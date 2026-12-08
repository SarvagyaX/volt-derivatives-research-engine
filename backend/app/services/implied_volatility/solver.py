import math
from dataclasses import dataclass

import numpy as np
from scipy.optimize import brentq

from app.services.greeks.analytical import calculate_greeks
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.validation import (
    OptionType,
    validate_finite,
    validate_option_type,
)


@dataclass(frozen=True)
class PriceVolatilityPoint:
    """Single point on the BSM price-versus-volatility curve."""

    volatility: float
    theoretical_price: float


@dataclass(frozen=True)
class ImpliedVolatilityResult:
    """Implied volatility solver output with explicit convergence diagnostics."""

    implied_volatility: float | None
    converged: bool
    method_used: str
    iterations: int
    pricing_error: float | None
    tolerance: float
    lower_bound: float
    upper_bound: float
    failure_reason: str | None
    price_vs_volatility_curve: list[PriceVolatilityPoint]


def european_no_arbitrage_bounds(
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    option_type: OptionType,
) -> tuple[float, float]:
    """Compute exact European no-arbitrage lower and upper option price bounds."""
    disc_spot = spot * math.exp(-dividend_yield * time_to_maturity)
    disc_strike = strike * math.exp(-rate * time_to_maturity)
    if option_type == "call":
        lower = max(disc_spot - disc_strike, 0.0)
        upper = disc_spot
    else:
        lower = max(disc_strike - disc_spot, 0.0)
        upper = disc_strike
    return lower, upper


def solve_implied_volatility(
    market_price: float,
    spot: float,
    strike: float,
    time_to_maturity: float,
    rate: float,
    dividend_yield: float,
    option_type: OptionType = "call",
    tolerance: float = 1e-8,
    max_iterations: int = 100,
    initial_guess: float = 0.25,
) -> ImpliedVolatilityResult:
    """
    Recover BSM implied volatility from a market option price.

    Uses safeguarded Newton-Raphson with bracket clamping and Brent's method as a fallback.
    """
    opt_type = validate_option_type(option_type)
    mkt_price = validate_finite("market_price", market_price)
    s = validate_finite("spot", spot)
    k = validate_finite("strike", strike)
    t = validate_finite("time_to_maturity", time_to_maturity)
    r = validate_finite("rate", rate)
    q = validate_finite("dividend_yield", dividend_yield)
    tol = validate_finite("tolerance", tolerance)

    if s <= 0.0:
        raise ValueError(f"spot must be strictly positive (got {s}).")
    if k <= 0.0:
        raise ValueError(f"strike must be strictly positive (got {k}).")
    if t <= 0.0:
        raise ValueError("time_to_maturity must be strictly positive (> 0) to solve for implied volatility.")
    if tol <= 0.0 or tol > 1e-2:
        raise ValueError(f"tolerance must be in (0, 1e-2] (got {tol}).")
    if max_iterations < 1 or max_iterations > 500:
        raise ValueError(f"max_iterations must be in [1, 500] (got {max_iterations}).")
    if mkt_price < 0.0:
        raise ValueError(f"market_price cannot be negative (got {mkt_price}).")

    lower_bound, upper_bound = european_no_arbitrage_bounds(s, k, t, r, q, opt_type)

    def build_curve(highlight_vol: float | None = None) -> list[PriceVolatilityPoint]:
        max_v = max(1.0, (highlight_vol * 1.6) if highlight_vol else 1.0)
        max_v = min(max_v, 5.0)
        vols = np.linspace(0.01, max_v, 41)
        return [
            PriceVolatilityPoint(
                volatility=float(v),
                theoretical_price=price_black_scholes(s, k, t, r, q, float(v), opt_type).price,
            )
            for v in vols
        ]

    # Check theoretical no-arbitrage bounds
    bound_tol = 1e-12
    if mkt_price < lower_bound - bound_tol:
        return ImpliedVolatilityResult(
            implied_volatility=None,
            converged=False,
            method_used="rejected_arbitrage_bound",
            iterations=0,
            pricing_error=None,
            tolerance=tol,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            failure_reason=(
                f"Market price ({mkt_price:.6f}) violates the European no-arbitrage lower bound "
                f"({lower_bound:.6f}). No positive volatility can produce this price."
            ),
            price_vs_volatility_curve=build_curve(),
        )
    if mkt_price >= upper_bound - bound_tol:
        return ImpliedVolatilityResult(
            implied_volatility=None,
            converged=False,
            method_used="rejected_arbitrage_bound",
            iterations=0,
            pricing_error=None,
            tolerance=tol,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            failure_reason=(
                f"Market price ({mkt_price:.6f}) equals or exceeds the European upper bound "
                f"({upper_bound:.6f}). Implied volatility diverges to infinity."
            ),
            price_vs_volatility_curve=build_curve(),
        )

    # Exact lower-bound case corresponds to zero volatility
    if abs(mkt_price - lower_bound) <= tol:
        return ImpliedVolatilityResult(
            implied_volatility=0.0,
            converged=True,
            method_used="boundary_zero_vol",
            iterations=0,
            pricing_error=mkt_price - lower_bound,
            tolerance=tol,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            failure_reason=None,
            price_vs_volatility_curve=build_curve(0.25),
        )

    def objective(vol: float) -> float:
        return price_black_scholes(s, k, t, r, q, vol, opt_type).price - mkt_price

    # Establish finite bracket [vol_low, vol_high]
    vol_low = 1e-12
    vol_high = 5.0
    while objective(vol_high) < 0.0 and vol_high < 50.0:
        vol_high *= 2.0
    if objective(vol_low) > 0.0:
        vol_low = 0.0

    if objective(vol_low) > 0.0 or objective(vol_high) < 0.0:
        return ImpliedVolatilityResult(
            implied_volatility=None,
            converged=False,
            method_used="bracket_failed",
            iterations=0,
            pricing_error=None,
            tolerance=tol,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            failure_reason=(
                "Could not bracket implied volatility within [1e-8, 50.0]. "
                "Market price may be indistinguishable from asymptotic bounds at machine precision."
            ),
            price_vs_volatility_curve=build_curve(),
        )

    # Safeguarded Newton-Raphson
    sigma = min(max(float(initial_guess), vol_low * 10.0), vol_high * 0.5)
    if not math.isfinite(sigma) or sigma <= 0.0:
        sigma = 0.25

    newton_iters = 0
    for it in range(1, max_iterations + 1):
        newton_iters = it
        diff = objective(sigma)
        if abs(diff) <= tol:
            return ImpliedVolatilityResult(
                implied_volatility=sigma,
                converged=True,
                method_used="newton_raphson",
                iterations=it,
                pricing_error=diff,
                tolerance=tol,
                lower_bound=lower_bound,
                upper_bound=upper_bound,
                failure_reason=None,
                price_vs_volatility_curve=build_curve(sigma),
            )

        # Tighten bracket using sign of diff
        if diff < 0.0:
            vol_low = max(vol_low, sigma)
        else:
            vol_high = min(vol_high, sigma)

        vega_unit = calculate_greeks(s, k, t, r, q, sigma, opt_type).vega_per_unit
        if vega_unit <= 1e-10 or not math.isfinite(vega_unit):
            # Bisect inside bracket when Vega vanishes (deep ITM/OTM or extreme wings)
            sigma = 0.5 * (vol_low + vol_high)
            continue

        candidate = sigma - diff / vega_unit
        if not math.isfinite(candidate) or candidate <= vol_low or candidate >= vol_high:
            sigma = 0.5 * (vol_low + vol_high)
        else:
            sigma = candidate

    # Robust Brent's method fallback
    brent_budget = max(max_iterations, 100)
    try:
        root, r_info = brentq(
            objective,
            vol_low,
            vol_high,
            xtol=tol,
            rtol=1e-12,
            maxiter=brent_budget,
            full_output=True,
        )
        err = objective(float(root))
        if r_info.converged and abs(err) <= max(tol * 10.0, 1e-7):
            return ImpliedVolatilityResult(
                implied_volatility=float(root),
                converged=True,
                method_used="brent_fallback",
                iterations=newton_iters + int(r_info.iterations),
                pricing_error=err,
                tolerance=tol,
                lower_bound=lower_bound,
                upper_bound=upper_bound,
                failure_reason=None,
                price_vs_volatility_curve=build_curve(float(root)),
            )
    except Exception as exc:  # pragma: no cover - defensive fallback
        return ImpliedVolatilityResult(
            implied_volatility=None,
            converged=False,
            method_used="brent_fallback",
            iterations=newton_iters,
            pricing_error=None,
            tolerance=tol,
            lower_bound=lower_bound,
            upper_bound=upper_bound,
            failure_reason=f"Brent fallback failed: {exc}",
            price_vs_volatility_curve=build_curve(),
        )

    return ImpliedVolatilityResult(
        implied_volatility=None,
        converged=False,
        method_used="brent_fallback",
        iterations=newton_iters + max_iterations,
        pricing_error=None,
        tolerance=tol,
        lower_bound=lower_bound,
        upper_bound=upper_bound,
        failure_reason="Solver reached maximum iteration budget without meeting tolerance.",
        price_vs_volatility_curve=build_curve(),
    )
