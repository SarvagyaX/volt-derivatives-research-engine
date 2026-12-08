import math

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app
from app.services.greeks.analytical import calculate_greeks
from app.services.portfolio.risk_engine import (
    PortfolioPositionInput,
    ScenarioShockInput,
    analyze_portfolio_risk,
)
from app.services.pricing.black_scholes import price_black_scholes
from app.services.risk.var_es import calculate_portfolio_var_es


def test_portfolio_valuation_greeks_aggregation_and_multi_underlying_guard():
    pos_a = PortfolioPositionInput(
        position_id="p1",
        underlying="EQ_A",
        instrument_type="call",
        side="long",
        quantity=2,
        multiplier=100,
        spot=100.0,
        strike=100.0,
        time_to_maturity=1.0,
        volatility=0.25,
        rate=0.05,
        dividend_yield=0.02,
    )
    pos_b = PortfolioPositionInput(
        position_id="p2",
        underlying="EQ_A",
        instrument_type="put",
        side="short",
        quantity=1,
        multiplier=50,
        spot=100.0,
        strike=95.0,
        time_to_maturity=0.5,
        volatility=0.28,
        rate=0.05,
        dividend_yield=0.02,
    )

    shock = ScenarioShockInput(spot_shock_pct=0.05, vol_shock_pts=0.02, days_decay=10.0)
    res = analyze_portfolio_risk([pos_a, pos_b], scenario_shock=shock)

    # Independent verification
    v1 = 200.0 * price_black_scholes(100.0, 100.0, 1.0, 0.05, 0.02, 0.25, "call").price
    v2 = -50.0 * price_black_scholes(100.0, 95.0, 0.5, 0.05, 0.02, 0.28, "put").price
    g1 = calculate_greeks(100.0, 100.0, 1.0, 0.05, 0.02, 0.25, "call")
    g2 = calculate_greeks(100.0, 95.0, 0.5, 0.05, 0.02, 0.28, "put")

    assert res.total_value == pytest.approx(v1 + v2, abs=1e-8)
    assert res.aggregated_delta == pytest.approx(200.0 * g1.delta - 50.0 * g2.delta, abs=1e-8)
    assert res.aggregated_vega_per_1pct == pytest.approx(200.0 * g1.vega_per_1pct - 50.0 * g2.vega_per_1pct, abs=1e-8)
    assert res.has_mixed_maturities is True
    assert res.scenario is not None
    assert res.scenario.scenario_pnl == pytest.approx(res.scenario.shocked_value - res.scenario.base_value, abs=1e-8)
    assert len(res.stress_matrix) == 5
    assert len(res.stress_matrix[0]) == 7

    # Mixed underlyings must NOT silently add incompatible share Deltas
    pos_other = PortfolioPositionInput(
        position_id="p3",
        underlying="EQ_B",
        instrument_type="stock",
        side="long",
        quantity=100,
        multiplier=1,
        spot=250.0,
    )
    multi = analyze_portfolio_risk([pos_a, pos_other])
    assert multi.has_multiple_underlyings is True
    assert multi.aggregated_delta is None
    assert len(multi.by_underlying) == 2


def test_var_expected_shortfall_conventions_reproducibility_and_backtest():
    # Pure stock portfolio: exact analytical parametric VaR/ES verifiable independently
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
    rng = np.random.default_rng(10)
    rets = (0.015 * rng.standard_normal(250)).tolist()

    var95 = calculate_portfolio_var_es(
        pos, confidence_level=0.95, horizon_days=1, simulations=10_000, seed=42, historical_log_returns={"EQ_A": rets}
    )
    var99 = calculate_portfolio_var_es(
        pos, confidence_level=0.99, horizon_days=1, simulations=10_000, seed=42, historical_log_returns={"EQ_A": rets}
    )

    assert var95.historical is not None
    assert var95.historical.expected_shortfall >= var95.historical.var
    assert var95.parametric.expected_shortfall >= var95.parametric.var
    assert var95.monte_carlo.expected_shortfall >= var95.monte_carlo.var
    assert var99.monte_carlo.var > var95.monte_carlo.var
    assert var95.backtest is not None
    assert var95.backtest.observations_tested == 250

    # Fixed seed reproducibility
    var95_repeat = calculate_portfolio_var_es(
        pos, confidence_level=0.95, horizon_days=1, simulations=10_000, seed=42, historical_log_returns={"EQ_A": rets}
    )
    assert var95.monte_carlo.var == var95_repeat.monte_carlo.var

    # Independent parametric check: 10,000 * std(rets) * norm.ppf(0.95)
    from scipy.stats import norm

    expected_param_var = 10_000.0 * float(np.std(rets, ddof=1)) * float(norm.ppf(0.95))
    assert var95.parametric.var == pytest.approx(expected_param_var, rel=1e-6)


def test_phase2_api_endpoints_and_experiment_registry(tmp_path):
    db_file = tmp_path / "test_phase2.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False}, future=True)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        # 1. Surface build with synthetic demo + evaluate
        surf_res = client.post("/api/v1/surfaces/build", json={"use_synthetic_demo": True})
        assert surf_res.status_code == 200
        assert surf_res.json()["is_synthetic"] is True
        assert len(surf_res.json()["svi_fits"]) >= 3

        eval_res = client.post(
            "/api/v1/surfaces/evaluate",
            json={"use_synthetic_demo": True, "query_strike": 100.0, "query_maturity": 0.5},
        )
        assert eval_res.status_code == 200
        assert 0.05 < eval_res.json()["interpolated_iv"] < 0.6

        # 2. Monte Carlo, LSMC, PDE
        contract = {
            "spot": 100.0,
            "strike": 100.0,
            "time_to_maturity": 1.0,
            "rate": 0.05,
            "dividend_yield": 0.02,
            "volatility": 0.25,
            "option_type": "put",
        }
        assert client.post("/api/v1/monte-carlo/price", json={**contract, "paths": 2000}).status_code == 200
        assert client.post("/api/v1/american/longstaff-schwartz", json={**contract, "paths": 2000}).status_code == 200
        assert (
            client.post(
                "/api/v1/pde/crank-nicolson",
                json={**contract, "exercise_style": "american", "spot_steps": 60, "time_steps": 60},
            ).status_code
            == 200
        )

        # 3. Portfolio & VaR
        port_payload = {
            "positions": [
                {
                    "position_id": "pos1",
                    "underlying": "EQ_A",
                    "instrument_type": "call",
                    "side": "long",
                    "quantity": 1,
                    "multiplier": 100,
                    "spot": 100.0,
                    "strike": 100.0,
                    "time_to_maturity": 0.5,
                    "volatility": 0.25,
                    "rate": 0.05,
                    "dividend_yield": 0.01,
                }
            ]
        }
        assert client.post("/api/v1/portfolio/analyze", json=port_payload).status_code == 200
        assert client.post("/api/v1/risk/var-es", json={**port_payload, "simulations": 1000}).status_code == 200

        # 4. Option chain synthetic dataset + experiments create/list/compare
        oc_res = client.post("/api/v1/datasets/option-chain/synthetic")
        assert oc_res.status_code == 200
        ds_id = oc_res.json()["id"]

        exp1 = client.post(
            "/api/v1/experiments",
            json={
                "name": "MC Run A",
                "category": "monte_carlo",
                "model": "GBM Control Variate",
                "parameters": {"paths": 2000, "sigma": 0.25},
                "results": {"price": 9.35},
                "dataset_id": ds_id,
                "seed": 42,
            },
        )
        exp2 = client.post(
            "/api/v1/experiments",
            json={
                "name": "MC Run B",
                "category": "monte_carlo",
                "model": "GBM Control Variate",
                "parameters": {"paths": 10000, "sigma": 0.25},
                "results": {"price": 9.37},
                "seed": 42,
            },
        )
        assert exp1.status_code == 200 and exp2.status_code == 200
        cmp_res = client.post(
            "/api/v1/experiments/compare",
            json={"experiment_ids": [exp1.json()["id"], exp2.json()["id"]]},
        )
        assert cmp_res.status_code == 200
        assert len(cmp_res.json()["experiments"]) == 2
        assert math.isfinite(cmp_res.json()["experiments"][0]["results"]["price"])

    app.dependency_overrides.clear()
    engine.dispose()
