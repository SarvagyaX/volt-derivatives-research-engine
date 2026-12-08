import pytest

from app.services.american.longstaff_schwartz import price_american_longstaff_schwartz
from app.services.monte_carlo.pricer import price_monte_carlo_european
from app.services.pde.crank_nicolson import price_pde_crank_nicolson
from app.services.pricing.binomial import price_binomial_crr
from app.services.pricing.black_scholes import price_black_scholes


def test_monte_carlo_reproducibility_bsm_convergence_and_variance_reduction():
    s, k, t, r, q, sigma = 100.0, 100.0, 1.0, 0.05, 0.02, 0.25
    bsm = price_black_scholes(s, k, t, r, q, sigma, "call").price

    mc1 = price_monte_carlo_european(s, k, t, r, q, sigma, "call", paths=25_000, steps=25, seed=123)
    mc2 = price_monte_carlo_european(s, k, t, r, q, sigma, "call", paths=25_000, steps=25, seed=123)
    assert mc1.standard.price == mc2.standard.price
    assert mc1.control_variate.price == mc2.control_variate.price

    # Control variate and Antithetic should measurably reduce SE vs Standard on ATM call
    assert mc1.control_variate.variance_reduction_improved is True
    assert mc1.control_variate.standard_error < mc1.standard.standard_error
    assert mc1.antithetic.standard_error < mc1.standard.standard_error

    # Benchmark agreement within 3.5 standard errors
    assert abs(mc1.control_variate.price - bsm) < 3.5 * mc1.control_variate.standard_error
    assert mc1.standard.ci_95_low < mc1.standard.price < mc1.standard.ci_95_high


def test_monte_carlo_rejects_invalid_resource_limits():
    with pytest.raises(ValueError):
        price_monte_carlo_european(100.0, 100.0, 1.0, 0.05, 0.0, 0.2, "call", paths=10)
    with pytest.raises(ValueError):
        price_monte_carlo_european(100.0, 100.0, 1.0, 0.05, 0.0, 0.2, "call", paths=500_000)


def test_longstaff_schwartz_american_put_and_non_div_call():
    # American ITM put: LSMC should exceed European BSM and sit close to CRR American
    s, k, t, r, q, sigma = 85.0, 100.0, 1.0, 0.06, 0.0, 0.22
    lsmc_put = price_american_longstaff_schwartz(
        s, k, t, r, q, sigma, option_type="put", paths=25_000, steps=50, basis="laguerre", degree=3, seed=42
    )
    assert lsmc_put.price > lsmc_put.bsm_european_benchmark + 0.5
    assert lsmc_put.early_exercise_path_fraction > 0.0
    assert abs(lsmc_put.price - lsmc_put.crr_american_benchmark) < max(0.25, 4.0 * lsmc_put.standard_error)

    # Polynomial basis also works cleanly
    lsmc_poly = price_american_longstaff_schwartz(
        s, k, t, r, q, sigma, option_type="put", paths=15_000, steps=40, basis="polynomial", degree=3, seed=42
    )
    assert abs(lsmc_poly.price - lsmc_poly.crr_american_benchmark) < 0.30

    # Non-dividend-paying American call matches European BSM closely
    lsmc_call = price_american_longstaff_schwartz(
        105.0, 100.0, 1.0, 0.05, 0.0, 0.25, option_type="call", paths=20_000, steps=40, seed=7
    )
    assert abs(lsmc_call.price - lsmc_call.bsm_european_benchmark) < 0.25


def test_crank_nicolson_pde_european_american_and_grid_convergence():
    s, k, t, r, q, sigma = 100.0, 100.0, 1.0, 0.05, 0.02, 0.25
    bsm_call = price_black_scholes(s, k, t, r, q, sigma, "call").price
    pde_eu = price_pde_crank_nicolson(s, k, t, r, q, sigma, "call", "european", spot_steps=160, time_steps=160)
    assert abs(pde_eu.price - bsm_call) < 0.01
    # Grid convergence: finest resolution beats coarsest resolution
    assert abs(pde_eu.convergence_series[-1].error_vs_bsm) < abs(pde_eu.convergence_series[0].error_vs_bsm)

    # American ITM Put PDE vs CRR Binomial (N=500)
    crr_amer_put = price_binomial_crr(82.0, 100.0, 1.0, 0.07, 0.0, 0.22, "put", "american", steps=500).price
    pde_amer_put = price_pde_crank_nicolson(
        82.0, 100.0, 1.0, 0.07, 0.0, 0.22, "put", "american", spot_steps=200, time_steps=200
    )
    assert abs(pde_amer_put.price - crr_amer_put) < 0.025
    assert pde_amer_put.price > pde_amer_put.bsm_european_benchmark + 1.0
