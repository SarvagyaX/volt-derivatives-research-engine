import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_volt.db"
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
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_health_and_overview_endpoints(client: TestClient):
    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"

    ready = client.get("/api/v1/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"
    assert ready.json()["database_dialect"] == "sqlite"

    overview = client.get("/api/v1/overview")
    assert overview.status_code == 200
    body = overview.json()
    assert body["engine_status"] == "operational"
    assert len(body["sample_scenarios"]) >= 3
    assert all(sc["is_synthetic"] is True for sc in body["sample_scenarios"])


def test_pricing_endpoints_and_recent_history(client: TestClient):
    payload = {
        "spot": 100.0,
        "strike": 100.0,
        "time_to_maturity": 1.0,
        "rate": 0.05,
        "dividend_yield": 0.02,
        "volatility": 0.25,
        "option_type": "call",
    }
    bsm_res = client.post("/api/v1/pricing/black-scholes", json=payload)
    assert bsm_res.status_code == 200
    bsm_price = bsm_res.json()["price"]
    assert bsm_price > 0

    bin_res = client.post(
        "/api/v1/pricing/binomial",
        json={**payload, "exercise_style": "american", "steps": 250},
    )
    assert bin_res.status_code == 200
    assert bin_res.json()["steps"] == 250

    cmp_res = client.post("/api/v1/pricing/compare", json={**payload, "steps": 200})
    assert cmp_res.status_code == 200
    assert len(cmp_res.json()["convergence_series"]) >= 5

    # Recent calculations recorded in SQLite
    recent = client.get("/api/v1/calculations/recent")
    assert recent.status_code == 200
    assert len(recent.json()) == 3


def test_greeks_and_iv_endpoints_and_validation(client: TestClient):
    g_res = client.post(
        "/api/v1/greeks/calculate",
        json={
            "spot": 100.0,
            "strike": 100.0,
            "time_to_maturity": 1.0,
            "rate": 0.05,
            "dividend_yield": 0.01,
            "volatility": 0.25,
            "option_type": "call",
            "sweep_axis": "spot",
            "sweep_points": 21,
        },
    )
    assert g_res.status_code == 200
    g_body = g_res.json()
    assert g_body["numerical_check"] is not None
    assert len(g_body["sensitivity_curve"]) == 21
    assert "percentage-point" in g_body["conventions"]["vega"]

    theo = g_body["theoretical_price"]
    iv_res = client.post(
        "/api/v1/implied-volatility/solve",
        json={
            "market_price": theo,
            "spot": 100.0,
            "strike": 100.0,
            "time_to_maturity": 1.0,
            "rate": 0.05,
            "dividend_yield": 0.01,
            "option_type": "call",
        },
    )
    assert iv_res.status_code == 200
    assert iv_res.json()["converged"] is True
    assert iv_res.json()["implied_volatility"] == pytest.approx(0.25, abs=1e-6)

    # Validation error for negative spot
    bad = client.post(
        "/api/v1/pricing/black-scholes",
        json={
            "spot": -1.0,
            "strike": 100.0,
            "time_to_maturity": 1.0,
            "rate": 0.05,
            "dividend_yield": 0.0,
            "volatility": 0.2,
            "option_type": "call",
        },
    )
    assert bad.status_code == 422


def test_strategies_datasets_and_historical_volatility_endpoints(client: TestClient):
    presets = client.get("/api/v1/strategies/presets?spot=100&multiplier=100")
    assert presets.status_code == 200
    assert len(presets.json()["presets"]) == 11

    ic = next(p for p in presets.json()["presets"] if p["preset_id"] == "iron_condor")
    payoff_res = client.post(
        "/api/v1/strategies/payoff",
        json={
            "strategy_name": ic["strategy_name"],
            "legs": ic["legs"],
            "min_spot": 70.0,
            "max_spot": 130.0,
            "points": 61,
        },
    )
    assert payoff_res.status_code == 200
    assert len(payoff_res.json()["breakeven_points"]) == 2

    # Upload valid CSV
    csv_content = (
        b"date,price\n"
        b"2026-01-02,100.0\n"
        b"2026-01-05,101.2\n"
        b"2026-01-06,99.8\n"
        b"2026-01-07,102.4\n"
        b"2026-01-08,103.1\n"
        b"2026-01-09,101.9\n"
    )
    up_res = client.post(
        "/api/v1/datasets/upload",
        files={"file": ("prices.csv", csv_content, "text/csv")},
        data={"source_description": "Unit test uploaded series"},
    )
    assert up_res.status_code == 200
    ds_meta = up_res.json()
    assert ds_meta["is_synthetic"] is False
    assert ds_meta["data_mode"] == "user_imported"
    assert len(ds_meta["sha256_checksum"]) == 64

    hv_res = client.post(
        "/api/v1/volatility/historical",
        json={"dataset_id": ds_meta["id"], "windows": [2, 4], "annualization_factor": 252},
    )
    assert hv_res.status_code == 200
    hv_body = hv_res.json()
    assert hv_body["dataset"]["id"] == ds_meta["id"]
    assert hv_body["full_sample_annualized_vol"] > 0

    # Synthetic dataset endpoint clearly labelled
    synth_res = client.post(
        "/api/v1/datasets/synthetic",
        json={"regime": "moderate_vol", "days": 90, "initial_spot": 100.0, "seed": 42},
    )
    assert synth_res.status_code == 200
    assert synth_res.json()["is_synthetic"] is True
    assert synth_res.json()["data_mode"] == "synthetic_demo"

    # Bad CSV rejected with 422
    bad_csv = b"date,price\n2026-01-05,100\n2026-01-02,101\n2026-01-03,102\n"
    bad_up = client.post(
        "/api/v1/datasets/upload",
        files={"file": ("bad_order.csv", bad_csv, "text/csv")},
    )
    assert bad_up.status_code == 422
