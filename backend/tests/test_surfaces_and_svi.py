import math

import numpy as np
import pytest

from app.services.data.datasets import (
    generate_synthetic_option_chain_dataset,
    parse_and_validate_option_chain_csv,
)
from app.services.pricing.black_scholes import price_black_scholes
from app.services.surfaces.surface import (
    SurfaceQuoteInput,
    build_implied_volatility_surface,
    evaluate_surface_point,
)
from app.services.surfaces.svi import (
    SviParams,
    check_svi_slice_arbitrage,
    evaluate_raw_svi_variance,
    fit_raw_svi,
)


def test_svi_parameter_recovery_on_synthetic_slice():
    true_params = SviParams(a=0.025, b=0.18, rho=-0.42, m=0.03, sigma=0.14)
    spot, t, r, q = 100.0, 0.5, 0.04, 0.01
    fwd = spot * math.exp((r - q) * t)
    log_m = np.linspace(-0.35, 0.35, 11)
    strikes = [float(fwd * math.exp(k)) for k in log_m]
    w_true = evaluate_raw_svi_variance(log_m, true_params)
    ivs = [float(math.sqrt(float(w) / t)) for w in w_true]

    fit = fit_raw_svi(strikes, ivs, spot, t, r, q)
    assert fit.converged is True
    assert fit.rmse_iv < 1e-4
    assert fit.max_abs_iv_error < 2e-4
    assert fit.params.rho == pytest.approx(true_params.rho, abs=0.02)
    assert fit.arbitrage.butterfly_arbitrage_free is True


def test_svi_detects_butterfly_arbitrage_violation():
    # Extreme steep wing / negative curvature parameter combination violating Gatheral g(k) >= 0
    bad_params = SviParams(a=0.002, b=0.85, rho=-0.92, m=0.0, sigma=0.02)
    arb = check_svi_slice_arbitrage(bad_params)
    assert arb.butterfly_arbitrage_free is False
    assert arb.min_g_value < 0.0
    assert len(arb.warnings) >= 1


def test_surface_extraction_interpolation_and_calendar_arbitrage_detection():
    spot, r, q = 100.0, 0.04, 0.01
    strikes = [85.0, 92.5, 100.0, 107.5, 115.0]
    quotes: list[SurfaceQuoteInput] = []

    # Deliberately invert total variance: T=0.25 has HIGHER total variance than T=0.75!
    for k in strikes:
        p_short = price_black_scholes(spot, k, 0.25, r, q, 0.45, "call").price
        p_long = price_black_scholes(spot, k, 0.75, r, q, 0.20, "call").price
        quotes.append(SurfaceQuoteInput(strike=k, maturity_years=0.25, market_price=p_short, option_type="call"))
        quotes.append(SurfaceQuoteInput(strike=k, maturity_years=0.75, market_price=p_long, option_type="call"))

    # Add one impossible arbitrage quote (price > spot) that must be rejected without crashing
    quotes.append(SurfaceQuoteInput(strike=100.0, maturity_years=0.25, market_price=120.0, option_type="call"))

    surf = build_implied_volatility_surface(spot, r, q, quotes, fit_svi_slices=True)
    assert surf.rejected_count == 1
    assert surf.arbitrage_report.calendar_arbitrage_free is False
    assert len(surf.arbitrage_report.calendar_violations) >= 1

    # Interior evaluation vs extrapolation warning
    iv_mid, extrap_mid, warn_mid = evaluate_surface_point(surf, 100.0, 0.50)
    assert extrap_mid is False
    assert warn_mid is None
    assert 0.15 < iv_mid < 0.50

    _, extrap_out, warn_out = evaluate_surface_point(surf, 150.0, 2.0)
    assert extrap_out is True
    assert warn_out is not None and "outside observed grid" in warn_out


def test_option_chain_csv_validation_and_mid_vs_last():
    valid_csv = (
        b"observation_date,underlying,spot,strike,expiry,option_type,bid,ask,last_price\n"
        b"2026-11-30,AAPL,100,95,2027-03-30,call,8.2,8.6,8.3\n"
        b"2026-11-30,AAPL,100,100,2027-03-30,call,5.1,5.5,5.2\n"
    )
    parsed = parse_and_validate_option_chain_csv(valid_csv, "chain.csv", preferred_price_source="mid")
    assert parsed.row_count == 2
    assert parsed.observations[0].selected_price == pytest.approx(8.4)
    assert parsed.observations[0].price_source_used == "mid"

    # Crossed bid/ask rejected
    crossed_csv = (
        b"observation_date,underlying,spot,strike,expiry,option_type,bid,ask\n"
        b"2026-11-30,AAPL,100,95,2027-03-30,call,9.0,8.5\n"
    )
    with pytest.raises(ValueError, match="Crossed bid/ask"):
        parse_and_validate_option_chain_csv(crossed_csv, "crossed.csv")

    # Duplicate contract rejected
    dup_csv = (
        b"observation_date,underlying,spot,strike,expiry,option_type,bid,ask\n"
        b"2026-11-30,AAPL,100,95,2027-03-30,call,8.2,8.6\n"
        b"2026-11-30,AAPL,100,95,2027-03-30,call,8.3,8.7\n"
    )
    with pytest.raises(ValueError, match="Duplicate option contract"):
        parse_and_validate_option_chain_csv(dup_csv, "dup.csv")

    synth_chain = generate_synthetic_option_chain_dataset()
    assert synth_chain.is_synthetic is True
    assert synth_chain.dataset_type == "option_chain"
    assert synth_chain.row_count == 36
