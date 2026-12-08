import math

import pytest

from app.services.pricing.binomial import price_binomial_crr
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.comparison import compare_pricing_models


def _independent_norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def test_bsm_hull_benchmark_values():
    """Verify against classic Hull benchmark: S=42, K=40, T=0.5, r=0.10, q=0, sigma=0.20."""
    call_res = price_black_scholes(
        spot=42.0,
        strike=40.0,
        time_to_maturity=0.5,
        rate=0.10,
        dividend_yield=0.0,
        volatility=0.20,
        option_type="call",
    )
    put_res = price_black_scholes(
        spot=42.0,
        strike=40.0,
        time_to_maturity=0.5,
        rate=0.10,
        dividend_yield=0.0,
        volatility=0.20,
        option_type="put",
    )
    assert call_res.price == pytest.approx(4.759422392871532, abs=1e-9)
    assert put_res.price == pytest.approx(0.8085993729000922, abs=1e-9)


def test_bsm_independent_reference_with_dividend_yield():
    """Compare BSM output against an independent math.erf reference implementation."""
    s, k, t, r, q, sigma = 105.0, 100.0, 0.75, 0.045, 0.025, 0.28
    d1 = (math.log(s / k) + (r - q + 0.5 * sigma**2) * t) / (sigma * math.sqrt(t))
    d2 = d1 - sigma * math.sqrt(t)
    ref_call = s * math.exp(-q * t) * _independent_norm_cdf(d1) - k * math.exp(-r * t) * _independent_norm_cdf(d2)
    ref_put = k * math.exp(-r * t) * _independent_norm_cdf(-d2) - s * math.exp(-q * t) * _independent_norm_cdf(-d1)

    call_res = price_black_scholes(s, k, t, r, q, sigma, "call")
    put_res = price_black_scholes(s, k, t, r, q, sigma, "put")
    assert call_res.price == pytest.approx(ref_call, abs=1e-12)
    assert put_res.price == pytest.approx(ref_put, abs=1e-12)


@pytest.mark.parametrize(
    "spot,strike,t,r,q,sigma",
    [
        (100.0, 100.0, 1.0, 0.05, 0.0, 0.2),
        (120.0, 95.0, 0.25, 0.03, 0.04, 0.35),
        (80.0, 110.0, 2.0, 0.01, 0.06, 0.45),
    ],
)
def test_dividend_adjusted_put_call_parity_and_bounds(spot, strike, t, r, q, sigma):
    call_p = price_black_scholes(spot, strike, t, r, q, sigma, "call").price
    put_p = price_black_scholes(spot, strike, t, r, q, sigma, "put").price

    disc_spot = spot * math.exp(-q * t)
    disc_strike = strike * math.exp(-r * t)

    # Dividend-adjusted put-call parity: C - P = S e^{-qT} - K e^{-rT}
    assert (call_p - put_p) == pytest.approx(disc_spot - disc_strike, abs=1e-10)

    # No-arbitrage bounds
    assert max(disc_spot - disc_strike, 0.0) - 1e-12 <= call_p <= disc_spot + 1e-12
    assert max(disc_strike - disc_spot, 0.0) - 1e-12 <= put_p <= disc_strike + 1e-12


def test_bsm_monotonicity_spot_and_volatility():
    spots = [70.0, 90.0, 100.0, 110.0, 130.0]
    call_prices = [price_black_scholes(s, 100.0, 1.0, 0.05, 0.02, 0.25, "call").price for s in spots]
    put_prices = [price_black_scholes(s, 100.0, 1.0, 0.05, 0.02, 0.25, "put").price for s in spots]
    assert all(call_prices[i] < call_prices[i + 1] for i in range(len(spots) - 1))
    assert all(put_prices[i] > put_prices[i + 1] for i in range(len(spots) - 1))

    vols = [0.05, 0.15, 0.30, 0.60]
    call_v = [price_black_scholes(100.0, 100.0, 1.0, 0.05, 0.02, v, "call").price for v in vols]
    put_v = [price_black_scholes(100.0, 100.0, 1.0, 0.05, 0.02, v, "put").price for v in vols]
    assert all(call_v[i] < call_v[i + 1] for i in range(len(vols) - 1))
    assert all(put_v[i] < put_v[i + 1] for i in range(len(vols) - 1))


def test_bsm_expiry_and_zero_volatility_boundaries():
    # At expiry T = 0
    assert price_black_scholes(112.0, 100.0, 0.0, 0.05, 0.02, 0.3, "call").price == pytest.approx(12.0)
    assert price_black_scholes(85.0, 100.0, 0.0, 0.05, 0.02, 0.3, "call").price == pytest.approx(0.0)
    assert price_black_scholes(85.0, 100.0, 0.0, 0.05, 0.02, 0.3, "put").price == pytest.approx(15.0)

    # Zero volatility T > 0
    s, k, t, r, q = 100.0, 98.0, 1.0, 0.06, 0.01
    expected_call = max(s * math.exp(-q * t) - k * math.exp(-r * t), 0.0)
    assert price_black_scholes(s, k, t, r, q, 0.0, "call").price == pytest.approx(expected_call, abs=1e-12)


def test_bsm_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        price_black_scholes(-10.0, 100.0, 1.0, 0.05, 0.0, 0.2, "call")
    with pytest.raises(ValueError):
        price_black_scholes(100.0, 0.0, 1.0, 0.05, 0.0, 0.2, "call")
    with pytest.raises(ValueError):
        price_black_scholes(100.0, 100.0, -0.1, 0.05, 0.0, 0.2, "call")
    with pytest.raises(ValueError):
        price_black_scholes(100.0, 100.0, 1.0, 0.05, 0.0, float("nan"), "call")


def test_binomial_crr_convergence_to_bsm():
    bsm_call = price_black_scholes(100.0, 105.0, 1.0, 0.05, 0.02, 0.25, "call").price
    err_25 = abs(price_binomial_crr(100.0, 105.0, 1.0, 0.05, 0.02, 0.25, "call", "european", 25).price - bsm_call)
    err_200 = abs(price_binomial_crr(100.0, 105.0, 1.0, 0.05, 0.02, 0.25, "call", "european", 200).price - bsm_call)
    err_1000 = abs(price_binomial_crr(100.0, 105.0, 1.0, 0.05, 0.02, 0.25, "call", "european", 1000).price - bsm_call)

    assert err_1000 < 0.01
    assert err_1000 < err_25
    assert err_200 < 0.05


def test_american_vs_european_binomial_properties():
    # Deep ITM Put with positive interest rate: American strictly exceeds European
    euro_put = price_binomial_crr(80.0, 100.0, 1.0, 0.08, 0.0, 0.20, "put", "european", 200)
    amer_put = price_binomial_crr(80.0, 100.0, 1.0, 0.08, 0.0, 0.20, "put", "american", 200)
    assert amer_put.price > euro_put.price + 0.5
    assert amer_put.early_exercise_optimal is True

    # Non-dividend-paying call (q = 0, r >= 0): American equals European
    euro_call = price_binomial_crr(110.0, 100.0, 1.0, 0.05, 0.0, 0.25, "call", "european", 200)
    amer_call = price_binomial_crr(110.0, 100.0, 1.0, 0.05, 0.0, 0.25, "call", "american", 200)
    assert amer_call.price == pytest.approx(euro_call.price, abs=1e-10)
    assert amer_call.early_exercise_optimal is False

    # High dividend call: early exercise can become optimal
    comp = compare_pricing_models(130.0, 100.0, 1.0, 0.02, 0.09, 0.20, "call", steps=200)
    assert comp.binomial_american_price > comp.binomial_european_price
    assert comp.american_early_exercise_premium > 0.0


def test_bsm_and_binomial_negative_interest_rates_and_extreme_moneyness():
    # Negative interest rate r = -0.02, q = 0.01
    s, k, t, r, q, sigma = 100.0, 100.0, 1.0, -0.02, 0.01, 0.25
    c = price_black_scholes(s, k, t, r, q, sigma, "call").price
    p = price_black_scholes(s, k, t, r, q, sigma, "put").price
    assert (c - p) == pytest.approx(s * math.exp(-q * t) - k * math.exp(-r * t), abs=1e-10)

    # CRR high-step stability with large volatility/maturity (must remain finite, no NaN/Inf)
    hi = price_binomial_crr(100.0, 100.0, 5.0, 0.03, 0.01, 1.5, "call", "european", steps=3000)
    assert math.isfinite(hi.price)
    assert hi.price == pytest.approx(price_black_scholes(100.0, 100.0, 5.0, 0.03, 0.01, 1.5, "call").price, abs=0.05)

    # Deep ITM and deep OTM BSM sanity
    deep_itm = price_black_scholes(500.0, 50.0, 1.0, 0.04, 0.01, 0.2, "call").price
    deep_otm = price_black_scholes(10.0, 200.0, 0.5, 0.04, 0.01, 0.2, "call").price
    assert deep_itm == pytest.approx(500.0 * math.exp(-0.01) - 50.0 * math.exp(-0.04), abs=1e-8)
    assert 0.0 <= deep_otm < 1e-12

    # Invalid CRR probability when |(r - q)*dt| > sigma * sqrt(dt)
    with pytest.raises(ValueError, match="Risk-neutral probability"):
        price_binomial_crr(100.0, 100.0, 2.0, 0.30, 0.0, 0.05, "call", "european", steps=2)
