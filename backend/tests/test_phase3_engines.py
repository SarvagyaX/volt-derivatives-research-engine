import io
import json
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.services.benchmarks.compare import run_cross_model_benchmark
from app.services.data.datasets import sanitize_filename
from app.services.heston.calibration import calibrate_heston, generate_synthetic_heston_quotes
from app.services.heston.model import HestonParams, price_heston_cf, price_heston_mc
from app.services.portfolio.risk_engine import PortfolioPositionInput
from app.services.pricing.black_scholes import price_black_scholes
from app.services.risk.backtesting import (
    compute_christoffersen_tests,
    compute_kupiec_pof,
    run_rolling_var_backtest,
)
from app.services.surfaces.ssvi import calibrate_joint_ssvi, evaluate_ssvi_total_variance


def test_ssvi_parameter_recovery_and_arbitrage_diagnostics():
    spot, r, q = 100.0, 0.04, 0.015
    maturities = [0.25, 0.5, 1.0]
    thetas_true = [0.014, 0.029, 0.060]
    rho_true, eta_true, gamma_true = -0.45, 0.65, 0.35

    observations: list[tuple[float, float, float]] = []
    for t, th in zip(maturities, thetas_true, strict=True):
        fwd = spot * math.exp((r - q) * t)
        for k_log in [-0.30, -0.15, 0.0, 0.15, 0.30]:
            strike = fwd * math.exp(k_log)
            w = float(evaluate_ssvi_total_variance(k_log, th, rho_true, eta_true, gamma_true))
            iv = math.sqrt(w / t)
            observations.append((t, strike, iv))

    res = calibrate_joint_ssvi(
        observations=observations,
        spot=spot,
        rate=r,
        dividend_yield=q,
        enforce_sufficient_conditions=True,
    )
    assert res.converged is True
    assert res.rmse_iv < 5e-4
    assert res.max_abs_iv_error < 1e-3
    assert res.params.rho == pytest.approx(rho_true, abs=0.05)
    assert res.arbitrage_report.theta_monotone_non_decreasing is True
    assert res.arbitrage_report.numerical_calendar_arbitrage_free is True
    assert res.arbitrage_report.numerical_butterfly_arbitrage_free is True
    assert res.arbitrage_report.sufficient_conditions_satisfied is True
    assert len(res.arbitrage_report.constraints_enforced_in_calibration) >= 2
    assert len(res.arbitrage_report.post_calibration_checks_performed) >= 2


def test_ssvi_unconstrained_vs_constrained_distinguishes_checks():
    spot, r, q = 100.0, 0.03, 0.01
    # Construct inverted calendar variance at ATM to trigger unconstrained vs constrained difference
    obs = [
        (0.25, 90.0, 0.32),
        (0.25, 100.0, 0.28),
        (0.25, 110.0, 0.26),
        (0.50, 90.0, 0.19),
        (0.50, 100.0, 0.17),
        (0.50, 110.0, 0.16),
    ]
    constrained = calibrate_joint_ssvi(obs, spot, r, q, enforce_sufficient_conditions=True)
    assert constrained.arbitrage_report.theta_monotone_non_decreasing is True

    unconstrained = calibrate_joint_ssvi(obs, spot, r, q, enforce_sufficient_conditions=False)
    assert unconstrained.arbitrage_report.theta_monotone_non_decreasing is False
    assert unconstrained.arbitrage_report.numerical_calendar_arbitrage_free is False
    assert len(unconstrained.arbitrage_report.unresolved_violations) >= 1


def test_heston_cf_put_call_parity_bsm_limit_and_feller_diagnostics():
    s, k, t, r, q = 100.0, 102.0, 1.0, 0.04, 0.015

    # 1. Exact dividend-adjusted Put-Call Parity under Heston
    hp = HestonParams(v0=0.05, kappa=2.0, theta=0.06, xi=0.40, rho=-0.65)
    assert hp.feller_satisfied is True  # 2*2*0.06 = 0.24 > 0.16
    c_res = price_heston_cf(s, k, t, r, q, hp, "call")
    p_res = price_heston_cf(s, k, t, r, q, hp, "put")
    lhs = c_res.price - p_res.price
    rhs = s * math.exp(-q * t) - k * math.exp(-r * t)
    assert lhs == pytest.approx(rhs, abs=1e-6)

    # 2. Black-Scholes limiting case: xi -> near 0, v0 == theta
    sigma = 0.24
    hp_bsm_limit = HestonParams(v0=sigma**2, kappa=1.5, theta=sigma**2, xi=0.002, rho=-0.3)
    h_call = price_heston_cf(s, k, t, r, q, hp_bsm_limit, "call")
    bsm_call = price_black_scholes(s, k, t, r, q, sigma, "call")
    assert abs(h_call.price - bsm_call.price) < 5e-4

    # 3. Feller condition violation detection
    hp_viol = HestonParams(v0=0.04, kappa=0.8, theta=0.04, xi=0.80, rho=-0.7)
    assert hp_viol.feller_satisfied is False  # 2*0.8*0.04=0.064 < 0.64
    assert hp_viol.feller_ratio == pytest.approx(0.064 / 0.64, rel=1e-9)


def test_heston_mc_full_truncation_matches_cf_and_is_reproducible():
    s, k, t, r, q = 100.0, 100.0, 0.75, 0.04, 0.01
    hp = HestonParams(v0=0.04, kappa=2.0, theta=0.05, xi=0.35, rho=-0.65)
    mc1 = price_heston_mc(s, k, t, r, q, hp, "put", paths=25_000, steps=120, seed=123)
    mc2 = price_heston_mc(s, k, t, r, q, hp, "put", paths=25_000, steps=120, seed=123)
    assert mc1.price == pytest.approx(mc2.price, abs=1e-12)
    assert abs(mc1.price - mc1.cf_benchmark_price) < max(0.08, 3.5 * mc1.standard_error)
    assert len(mc1.convergence_series) >= 3
    assert 0.0 <= mc1.negative_variance_fraction <= 1.0


def test_heston_calibration_recovers_synthetic_quotes():
    true_p = HestonParams(v0=0.04, kappa=2.0, theta=0.05, xi=0.35, rho=-0.65)
    quotes = generate_synthetic_heston_quotes(spot=100.0, rate=0.04, dividend_yield=0.01, true_params=true_p)
    res = calibrate_heston(quotes=quotes, spot=100.0, rate=0.04, dividend_yield=0.01)
    assert res.converged is True
    assert res.rmse_price < 0.05
    assert res.params.v0 == pytest.approx(true_p.v0, abs=0.01)


def test_rolling_var_backtest_no_lookahead_and_stat_tests():
    # 1. Known Kupiec / Christoffersen binary sequence check
    # 250 days, 12 exceptions -> 4.8% vs 5% expected
    kup = compute_kupiec_pof(observations=250, exceptions=12, confidence_level=0.95)
    assert kup.observations == 250
    assert kup.exceptions == 12
    assert kup.reject_at_5pct is False
    assert kup.p_value > 0.5

    # Clustered exceptions should trigger Christoffersen independence rejection
    clustered = [False] * 200
    for idx in range(50, 62):
        clustered[idx] = True
    kup_c = compute_kupiec_pof(observations=200, exceptions=12, confidence_level=0.95)
    chr_c = compute_christoffersen_tests(clustered, lr_uc=kup_c.lr_uc)
    assert chr_c.n11 == 11
    assert chr_c.reject_ind_at_5pct is True
    assert chr_c.p_value_ind < 0.01

    # 2. Strict look-ahead leakage invariance check
    rng = np.random.default_rng(77)
    returns = list(rng.normal(0.0, 0.014, size=110))
    pos = [
        PortfolioPositionInput(
            position_id="s1",
            underlying="EQ_A",
            instrument_type="stock",
            side="long",
            quantity=100,
            multiplier=1,
            spot=100.0,
        )
    ]
    base_bt = run_rolling_var_backtest(pos, returns, confidence_level=0.95, lookback_window=60, method="historical")

    # Mutate return at index 80 (strictly future relative to t=70 -> timeline index 10)
    mutated = list(returns)
    mutated[80] = -0.15
    mut_bt = run_rolling_var_backtest(pos, mutated, confidence_level=0.95, lookback_window=60, method="historical")

    # Predictions for t < 80 must be BIT-FOR-BIT identical
    for pt_a, pt_b in zip(base_bt.timeline[:20], mut_bt.timeline[:20], strict=True):
        assert pt_a.index == pt_b.index < 80
        assert pt_a.predicted_var == pytest.approx(pt_b.predicted_var, abs=1e-12)
        assert pt_a.predicted_es == pytest.approx(pt_b.predicted_es, abs=1e-12)


def test_cross_model_benchmark_consistency():
    res = run_cross_model_benchmark(
        spot=100.0,
        strike=105.0,
        time_to_maturity=0.75,
        rate=0.04,
        dividend_yield=0.015,
        volatility=0.25,
        option_type="put",
        crr_steps=250,
        mc_paths=15_000,
        mc_steps=40,
        pde_spot_steps=140,
        pde_time_steps=140,
        heston_kappa=2.0,
        heston_theta=0.0625,
        heston_xi=0.05,
        heston_rho=-0.5,
        seed=42,
    )
    by_id = {row.model_id: row for row in res.rows}
    assert by_id["crr_european"].abs_diff_vs_reference < 0.05
    assert by_id["pde_european"].abs_diff_vs_reference < 0.03
    assert by_id["mc_control_variate"].abs_diff_vs_reference < max(0.08, 3.5 * (by_id["mc_control_variate"].numerical_error_estimate or 0.02))
    assert by_id["pde_american"].abs_diff_vs_reference < 0.08
    assert by_id["crr_american"].price >= by_id["crr_european"].price - 1e-9
    # Small xi in Heston should align closely with BSM
    assert abs(by_id["heston_cf"].price - by_id["bsm_european"].price) < 0.05


def test_security_filename_sanitization_and_phase3_api_lifecycle(tmp_path):
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("..\\..\\evil folder\\chain?.csv") == "chain_.csv"

    db_file = tmp_path / "phase3_api_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    testing_session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = testing_session()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        # 1. Security headers + health version 1.0.0
        health = client.get("/api/v1/health")
        assert health.status_code == 200
        assert health.json()["version"] == "1.0.0"
        assert health.headers.get("X-Content-Type-Options") == "nosniff"
        assert health.headers.get("X-Frame-Options") == "DENY"

        # 2. Reject oversized upload (> 10 MB)
        oversized = b"date,close\n" + (b"2026-01-01,100.0\n" * 650_000)
        up_big = client.post(
            "/api/v1/datasets/upload",
            files={"file": ("../../huge.csv", io.BytesIO(oversized), "text/csv")},
        )
        assert up_big.status_code == 413

        # 3. Synthetic multi-asset option chain + inspect with IV extraction
        syn = client.post("/api/v1/datasets/option-chain/synthetic?multi_asset=true")
        assert syn.status_code == 200
        ds_id = syn.json()["id"]
        inspect_res = client.get(
            f"/api/v1/datasets/option-chain/{ds_id}/inspect?underlying=SYNTH_EQ_A&extract_iv=true"
        )
        assert inspect_res.status_code == 200
        insp_body = inspect_res.json()
        assert set(insp_body["underlyings"]) == {"SYNTH_EQ_A", "SYNTH_EQ_B"}
        assert insp_body["filtered_contracts"] > 0
        assert insp_body["contracts"][0]["implied_volatility"] is not None

        # 4. SSVI integrated into surface build for filtered underlying
        surf = client.post(
            "/api/v1/surfaces/build",
            json={
                "dataset_id": ds_id,
                "underlying": "SYNTH_EQ_A",
                "spot": 100.0,
                "rate": 0.04,
                "dividend_yield": 0.015,
                "fit_svi_slices": True,
                "fit_joint_ssvi": True,
                "enforce_ssvi_constraints": True,
            },
        )
        assert surf.status_code == 200
        s_body = surf.json()
        assert s_body["ssvi_fit"] is not None
        assert s_body["ssvi_iv_grid"] is not None

        # 5. Heston price + calibrate + benchmark compare
        hp_res = client.post(
            "/api/v1/heston/price",
            json={
                "spot": 100.0,
                "strike": 100.0,
                "time_to_maturity": 0.5,
                "rate": 0.04,
                "dividend_yield": 0.01,
                "option_type": "call",
                "params": {"v0": 0.04, "kappa": 2.0, "theta": 0.05, "xi": 0.35, "rho": -0.6},
                "run_monte_carlo": True,
                "mc_paths": 3000,
                "mc_steps": 40,
            },
        )
        assert hp_res.status_code == 200
        assert hp_res.json()["monte_carlo"] is not None

        hc_res = client.post(
            "/api/v1/heston/calibrate",
            json={"use_synthetic_demo": True, "spot": 100.0, "rate": 0.04, "dividend_yield": 0.01},
        )
        assert hc_res.status_code == 200
        assert hc_res.json()["converged"] is True

        bm_res = client.post(
            "/api/v1/benchmarks/compare",
            json={
                "spot": 100.0,
                "strike": 100.0,
                "time_to_maturity": 0.5,
                "rate": 0.04,
                "dividend_yield": 0.01,
                "volatility": 0.22,
                "option_type": "put",
                "mc_paths": 3000,
                "mc_steps": 30,
                "pde_spot_steps": 60,
                "pde_time_steps": 60,
            },
        )
        assert bm_res.status_code == 200
        assert len(bm_res.json()["rows"]) >= 8

        # 6. Rolling VaR Backtest endpoint
        rng = np.random.default_rng(11)
        bt_res = client.post(
            "/api/v1/risk/backtest",
            json={
                "positions": [
                    {
                        "position_id": "eq1",
                        "underlying": "SPY",
                        "instrument_type": "stock",
                        "side": "long",
                        "quantity": 10,
                        "multiplier": 1,
                        "spot": 500.0,
                    }
                ],
                "log_returns": [float(x) for x in rng.normal(0.0, 0.012, size=90)],
                "confidence_level": 0.95,
                "lookback_window": 40,
                "method": "parametric",
            },
        )
        assert bt_res.status_code == 200
        assert bt_res.json()["tested_observations"] == 50

        # 7. Experiment CSV/JSON export & reproduction
        exp_create = client.post(
            "/api/v1/experiments",
            json={
                "name": "Phase 3 Heston Check",
                "category": "heston",
                "model": "Heston CF",
                "parameters": {
                    "spot": 100.0,
                    "strike": 100.0,
                    "time_to_maturity": 0.5,
                    "rate": 0.04,
                    "dividend_yield": 0.01,
                    "option_type": "call",
                    "v0": 0.04,
                    "kappa": 2.0,
                    "theta": 0.05,
                    "xi": 0.35,
                    "rho": -0.6,
                },
                "results": {"cf_price": 6.8},
                "seed": 42,
                "runtime_ms": 14.2,
            },
        )
        assert exp_create.status_code == 200
        exp_id = exp_create.json()["id"]

        exp_rep = client.post(f"/api/v1/experiments/{exp_id}/reproduce")
        assert exp_rep.status_code == 200
        assert exp_rep.json()["id"] != exp_id
        assert "[Reproduced" in exp_rep.json()["name"]
        assert exp_rep.json()["results"]["cf_price"] == pytest.approx(
            hp_res.json()["characteristic_function"]["price"], abs=1e-6
        )

        # Incomplete parameters should return 422 cleanly (not 500)
        exp_bad = client.post(
            "/api/v1/experiments",
            json={
                "name": "Incomplete Heston",
                "category": "heston",
                "model": "Heston CF",
                "parameters": {"v0": 0.04},
                "results": {},
            },
        )
        assert client.post(f"/api/v1/experiments/{exp_bad.json()['id']}/reproduce").status_code == 422

        export_json = client.get("/api/v1/experiments/export?format=json")
        assert export_json.status_code == 200
        parsed = json.loads(export_json.text)
        assert len(parsed) >= 2

        export_csv = client.get("/api/v1/experiments/export?format=csv")
        assert export_csv.status_code == 200
        assert "runtime_ms" in export_csv.text

        # Option-chain dataset sent to historical endpoints returns 422 (not 500)
        assert client.get(f"/api/v1/datasets/{ds_id}").status_code == 422
        assert (
            client.post(
                "/api/v1/volatility/historical",
                json={"dataset_id": ds_id, "windows": [10, 21], "annualization_factor": 252},
            ).status_code
            == 422
        )

    app.dependency_overrides.clear()
    engine.dispose()
