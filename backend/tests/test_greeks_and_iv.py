import math

import pytest

from app.services.greeks.analytical import calculate_greeks, calculate_numerical_greeks
from app.services.implied_volatility.solver import solve_implied_volatility
from app.services.pricing.black_scholes import price_black_scholes


@pytest.mark.parametrize(
    "spot,strike,t,r,q,sigma,option_type",
    [
        (100.0, 100.0, 1.0, 0.05, 0.0, 0.25, "call"),
        (100.0, 100.0, 1.0, 0.05, 0.0, 0.25, "put"),
        (125.0, 105.0, 0.5, 0.04, 0.03, 0.30, "call"),
        (82.0, 100.0, 1.5, 0.06, 0.02, 0.40, "put"),
    ],
)
def test_analytical_greeks_match_numerical_finite_differences(spot, strike, t, r, q, sigma, option_type):
    ana = calculate_greeks(spot, strike, t, r, q, sigma, option_type)
    num = calculate_numerical_greeks(spot, strike, t, r, q, sigma, option_type)

    assert ana.delta == pytest.approx(num.delta, abs=1e-5)
    assert ana.gamma == pytest.approx(num.gamma, abs=1e-5)
    assert ana.vega_per_1pct == pytest.approx(num.vega_per_1pct, abs=1e-5)
    assert ana.theta_annual == pytest.approx(num.theta_annual, abs=1e-4)
    assert ana.theta_daily == pytest.approx(num.theta_daily, abs=1e-6)
    assert ana.rho_per_1pct == pytest.approx(num.rho_per_1pct, abs=1e-5)


def test_greeks_dividend_put_call_identities_and_boundaries():
    s, k, t, r, q, sigma = 100.0, 100.0, 1.0, 0.05, 0.03, 0.25
    call_g = calculate_greeks(s, k, t, r, q, sigma, "call")
    put_g = calculate_greeks(s, k, t, r, q, sigma, "put")

    # Delta(call) - Delta(put) == exp(-qT)
    assert (call_g.delta - put_g.delta) == pytest.approx(math.exp(-q * t), abs=1e-12)
    # Gamma and Vega identical for European calls and puts
    assert call_g.gamma == pytest.approx(put_g.gamma, abs=1e-12)
    assert call_g.vega_per_1pct == pytest.approx(put_g.vega_per_1pct, abs=1e-12)
    # Daily vs annualized Theta convention
    assert call_g.theta_daily == pytest.approx(call_g.theta_annual / 365.0, abs=1e-12)

    # Expiry boundary
    exp_call = calculate_greeks(110.0, 100.0, 0.0, 0.05, 0.02, 0.25, "call")
    assert exp_call.delta == 1.0
    assert exp_call.gamma == 0.0
    assert exp_call.vega_per_1pct == 0.0
    assert exp_call.boundary_case == "at_expiry"

    # Near-zero volatility boundary (must not raise ZeroDivisionError or produce NaN)
    zero_vol_put = calculate_greeks(90.0, 100.0, 0.5, 0.05, 0.01, 1e-14, "put")
    assert zero_vol_put.boundary_case == "near_zero_volatility"
    assert math.isfinite(zero_vol_put.delta)
    assert zero_vol_put.gamma == 0.0
    assert zero_vol_put.vega_per_1pct == 0.0


@pytest.mark.parametrize("true_vol", [0.08, 0.22, 0.45, 0.95])
@pytest.mark.parametrize("option_type", ["call", "put"])
def test_implied_volatility_recovery(true_vol, option_type):
    s, k, t, r, q = 105.0, 100.0, 0.75, 0.04, 0.02
    theo_price = price_black_scholes(s, k, t, r, q, true_vol, option_type).price
    res = solve_implied_volatility(
        market_price=theo_price,
        spot=s,
        strike=k,
        time_to_maturity=t,
        rate=r,
        dividend_yield=q,
        option_type=option_type,
        tolerance=1e-9,
    )
    assert res.converged is True
    assert res.implied_volatility == pytest.approx(true_vol, abs=1e-7)
    assert res.pricing_error is not None and abs(res.pricing_error) <= 1e-8


def test_implied_volatility_deep_wing_brent_fallback():
    # Deep OTM option where initial Newton guess has near-zero Vega and triggers bracket/Brent safety
    s, k, t, r, q, true_vol = 50.0, 150.0, 0.25, 0.03, 0.0, 0.65
    theo_price = price_black_scholes(s, k, t, r, q, true_vol, "call").price
    res = solve_implied_volatility(
        market_price=theo_price,
        spot=s,
        strike=k,
        time_to_maturity=t,
        rate=r,
        dividend_yield=q,
        option_type="call",
        tolerance=1e-8,
        initial_guess=0.05,
    )
    assert res.converged is True
    assert res.implied_volatility == pytest.approx(true_vol, abs=1e-6)


def test_implied_volatility_rejects_impossible_and_invalid_inputs():
    # Below European call lower bound: S*exp(-qT) - K*exp(-rT) = 100 - 80*exp(-0.05) = 23.90...
    below_bound = solve_implied_volatility(
        market_price=18.0,
        spot=100.0,
        strike=80.0,
        time_to_maturity=1.0,
        rate=0.05,
        dividend_yield=0.0,
        option_type="call",
    )
    assert below_bound.converged is False
    assert below_bound.implied_volatility is None
    assert "lower bound" in (below_bound.failure_reason or "").lower()

    # Above European call upper bound (spot * exp(-qT) = 100)
    above_bound = solve_implied_volatility(
        market_price=101.0,
        spot=100.0,
        strike=80.0,
        time_to_maturity=1.0,
        rate=0.05,
        dividend_yield=0.0,
        option_type="call",
    )
    assert above_bound.converged is False
    assert "upper bound" in (above_bound.failure_reason or "").lower()

    with pytest.raises(ValueError):
        solve_implied_volatility(5.0, 100.0, 100.0, 0.0, 0.05, 0.0, "call")
    with pytest.raises(ValueError):
        solve_implied_volatility(float("nan"), 100.0, 100.0, 1.0, 0.05, 0.0, "call")


@pytest.mark.parametrize("true_vol", [0.02, 2.50, 6.00])
def test_implied_volatility_extreme_vol_and_negative_rate(true_vol):
    s, k, t, r, q = 100.0, 100.0, 0.5, -0.015, 0.01
    theo = price_black_scholes(s, k, t, r, q, true_vol, "put").price
    res = solve_implied_volatility(theo, s, k, t, r, q, "put", tolerance=1e-8, max_iterations=100)
    assert res.converged is True
    assert res.implied_volatility == pytest.approx(true_vol, rel=1e-5, abs=1e-6)
