import math

import pytest

from app.services.analytics.payoff import StrategyLeg, analyze_strategy_payoff, build_preset_legs
from app.services.analytics.volatility import PriceObservation, compute_historical_volatility
from app.services.data.datasets import generate_synthetic_demo_dataset, parse_and_validate_csv


def _pnl_at(curve, spot: float) -> tuple[float, float]:
    closest = min(curve, key=lambda pt: abs(pt.spot - spot))
    assert abs(closest.spot - spot) < 1e-6
    return closest.expiration_payoff, closest.net_pnl


def test_all_11_presets_payoff_and_breakevens():
    # 1. Long Call: K=100, prem=5, mult=100 -> BE=105, max_loss=-500, unbounded profit
    _, lc = build_preset_legs("long_call", spot=100.0, multiplier=100.0)
    res_lc = analyze_strategy_payoff(lc, 60.0, 140.0, points=81)
    assert res_lc.breakeven_points == [pytest.approx(105.20)]
    assert res_lc.max_loss == pytest.approx(-520.0)
    assert res_lc.is_max_profit_unbounded is True

    # 2. Short Call -> BE=105.20, max_profit=520, unbounded loss
    _, sc = build_preset_legs("short_call", spot=100.0, multiplier=100.0)
    res_sc = analyze_strategy_payoff(sc, 60.0, 140.0, points=81)
    assert res_sc.breakeven_points == [pytest.approx(105.20)]
    assert res_sc.max_profit == pytest.approx(520.0)
    assert res_sc.is_max_loss_unbounded is True

    # 3. Long Put: K=100, prem=4.80 -> BE=95.20, max_profit=(100-4.8)*100=9520, max_loss=-480
    _, lp = build_preset_legs("long_put", spot=100.0, multiplier=100.0)
    res_lp = analyze_strategy_payoff(lp, 60.0, 140.0, points=81)
    assert res_lp.breakeven_points == [pytest.approx(95.20)]
    assert res_lp.max_profit == pytest.approx(9520.0)
    assert res_lp.max_loss == pytest.approx(-480.0)

    # 4. Short Put -> BE=95.20, max_profit=480, max_loss=-9520
    _, sp = build_preset_legs("short_put", spot=100.0, multiplier=100.0)
    res_sp = analyze_strategy_payoff(sp, 60.0, 140.0, points=81)
    assert res_sp.breakeven_points == [pytest.approx(95.20)]
    assert res_sp.max_profit == pytest.approx(480.0)
    assert res_sp.max_loss == pytest.approx(-9520.0)

    # 5. Covered Call: stock@100 + short call K=105, prem=3.10 -> BE=96.90, max_profit=(5+3.1)*100=810
    _, cc = build_preset_legs("covered_call", spot=100.0, multiplier=100.0)
    res_cc = analyze_strategy_payoff(cc, 60.0, 140.0, points=81)
    assert res_cc.breakeven_points == [pytest.approx(96.90)]
    assert res_cc.max_profit == pytest.approx(810.0)
    assert res_cc.max_loss == pytest.approx(-9690.0)

    # 6. Protective Put: stock@100 + long put K=95, prem=2.90 -> BE=102.90, max_loss=(-5-2.9)*100=-790
    _, pp = build_preset_legs("protective_put", spot=100.0, multiplier=100.0)
    res_pp = analyze_strategy_payoff(pp, 60.0, 140.0, points=81)
    assert res_pp.breakeven_points == [pytest.approx(102.90)]
    assert res_pp.max_loss == pytest.approx(-790.0)
    assert res_pp.is_max_profit_unbounded is True

    # 7. Bull Call Spread: long 95C@7.40 + short 105C@2.80 -> net_debit=4.60, BE=99.60, max_profit=540, max_loss=-460
    _, bcs = build_preset_legs("bull_call_spread", spot=100.0, multiplier=100.0)
    res_bcs = analyze_strategy_payoff(bcs, 60.0, 140.0, points=81)
    assert res_bcs.breakeven_points == [pytest.approx(99.60)]
    assert res_bcs.max_profit == pytest.approx(540.0)
    assert res_bcs.max_loss == pytest.approx(-460.0)

    # 8. Bear Put Spread: long 105P@7.20 + short 95P@2.70 -> net_debit=4.50, BE=100.50, max_profit=550, max_loss=-450
    _, bps = build_preset_legs("bear_put_spread", spot=100.0, multiplier=100.0)
    res_bps = analyze_strategy_payoff(bps, 60.0, 140.0, points=81)
    assert res_bps.breakeven_points == [pytest.approx(100.50)]
    assert res_bps.max_profit == pytest.approx(550.0)
    assert res_bps.max_loss == pytest.approx(-450.0)

    # 9. Long Straddle: long 100C@5.20 + long 100P@4.80 -> debit=10.0, BEs=[90.0, 110.0], max_loss=-1000
    _, lst = build_preset_legs("long_straddle", spot=100.0, multiplier=100.0)
    res_lst = analyze_strategy_payoff(lst, 60.0, 140.0, points=81)
    assert res_lst.breakeven_points == [pytest.approx(90.0), pytest.approx(110.0)]
    assert res_lst.max_loss == pytest.approx(-1000.0)
    assert res_lst.is_max_profit_unbounded is True

    # 10. Long Strangle: long 95P@2.90 + long 105C@3.10 -> debit=6.0, BEs=[89.0, 111.0], max_loss=-600
    _, lsg = build_preset_legs("long_strangle", spot=100.0, multiplier=100.0)
    res_lsg = analyze_strategy_payoff(lsg, 60.0, 140.0, points=81)
    assert res_lsg.breakeven_points == [pytest.approx(89.0), pytest.approx(111.0)]
    assert res_lsg.max_loss == pytest.approx(-600.0)

    # 11. Iron Condor: +85P@1.10 -95P@2.90 -105C@3.10 +115C@1.20
    # net_credit=3.70, BEs=[91.30, 108.70], max_profit=370, max_loss=-630
    _, ic = build_preset_legs("iron_condor", spot=100.0, multiplier=100.0)
    res_ic = analyze_strategy_payoff(ic, 60.0, 140.0, points=81)
    assert res_ic.breakeven_points == [pytest.approx(91.30), pytest.approx(108.70)]
    assert res_ic.max_profit == pytest.approx(370.0)
    assert res_ic.max_loss == pytest.approx(-630.0)


def test_explicit_mixed_multipliers_and_payoff_vs_pnl_separation():
    # Two legs with different contract multipliers (e.g., 10 vs 100)
    legs = [
        StrategyLeg("call", "long", quantity=1, multiplier=10.0, strike=100.0, premium=4.0),
        StrategyLeg("put", "long", quantity=1, multiplier=100.0, strike=100.0, premium=2.0),
    ]
    res = analyze_strategy_payoff(legs, 80.0, 120.0, points=41)
    assert res.net_option_premium == pytest.approx(-(10.0 * 4.0 + 100.0 * 2.0))
    payoff_110, pnl_110 = _pnl_at(res.curve, 110.0)
    assert payoff_110 == pytest.approx(10.0 * 10.0)
    assert pnl_110 == pytest.approx(100.0 - 240.0)


def test_historical_volatility_exact_log_return_calculation():
    # Alternating +1% and -1% log returns: r = [0.01, -0.01, 0.01, -0.01]
    prices = [100.0]
    for r in [0.01, -0.01, 0.01, -0.01]:
        prices.append(prices[-1] * math.exp(r))
    obs = [PriceObservation(date=f"2026-01-0{i + 1}", price=p) for i, p in enumerate(prices)]

    res_sample = compute_historical_volatility(obs, windows=[2, 4], annualization_factor=252, use_sample_std=True)
    # sample std of [0.01, -0.01, 0.01, -0.01]: sum((x - 0)^2) = 4 * 0.0001 = 0.0004; / 3 = 0.00013333...
    expected_daily_sample = math.sqrt(0.0004 / 3.0)
    assert res_sample.full_sample_daily_vol == pytest.approx(expected_daily_sample, abs=1e-12)
    assert res_sample.full_sample_annualized_vol == pytest.approx(expected_daily_sample * math.sqrt(252.0), abs=1e-11)

    res_pop = compute_historical_volatility(obs, windows=[4], annualization_factor=252, use_sample_std=False)
    assert res_pop.full_sample_daily_vol == pytest.approx(0.01, abs=1e-12)


def test_csv_validation_rejects_bad_files_and_accepts_valid_csv():
    valid_csv = b"date,price\n2026-01-01,100.0\n2026-01-02,102.0\n2026-01-03,101.5\n2026-01-04,103.2\n"
    parsed = parse_and_validate_csv(valid_csv, "sample.csv")
    assert parsed.row_count == 4
    assert parsed.is_synthetic is False
    assert len(parsed.sha256_checksum) == 64

    # Missing column
    with pytest.raises(ValueError, match="missing required"):
        parse_and_validate_csv(b"dt,val\n2026-01-01,100\n2026-01-02,101\n2026-01-03,102\n", "bad.csv")

    # Duplicate date
    with pytest.raises(ValueError, match="Duplicate date"):
        parse_and_validate_csv(b"date,price\n2026-01-01,100\n2026-01-01,101\n2026-01-02,102\n", "dup.csv")

    # Non-chronological ordering
    with pytest.raises(ValueError, match="ascending chronological"):
        parse_and_validate_csv(b"date,price\n2026-01-03,100\n2026-01-02,101\n2026-01-04,102\n", "order.csv")

    # Non-positive price
    with pytest.raises(ValueError, match="strictly positive"):
        parse_and_validate_csv(b"date,price\n2026-01-01,100\n2026-01-02,0\n2026-01-03,102\n", "zero.csv")

    # Missing value
    with pytest.raises(ValueError, match="Missing price"):
        parse_and_validate_csv(b"date,price\n2026-01-01,100\n2026-01-02,\n2026-01-03,102\n", "missing.csv")

    # Invalid type
    with pytest.raises(ValueError, match="Invalid numeric"):
        parse_and_validate_csv(b"date,price\n2026-01-01,100\n2026-01-02,abc\n2026-01-03,102\n", "type.csv")


def test_synthetic_demo_dataset_is_explicitly_labelled():
    synth = generate_synthetic_demo_dataset(regime="moderate_vol", days=60, seed=7)
    assert synth.is_synthetic is True
    assert synth.data_mode == "synthetic_demo"
    assert "SYNTHETIC" in synth.source_description
    assert synth.row_count == 60
