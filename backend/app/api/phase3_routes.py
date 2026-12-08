import csv
import io
import json
import time
from dataclasses import asdict

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.phase2 import (
    ExperimentSchema,
    SsviArbitrageReportSchema,
    SsviFitResponse,
    SsviParamsSchema,
    SsviPointResidualSchema,
    SsviSliceDiagnosticsSchema,
)
from app.schemas.phase3 import (
    ChristoffersenTestSchema,
    CrossModelBenchmarkRequest,
    CrossModelBenchmarkResponse,
    EsBacktestDiagnosticsSchema,
    HestonCalibratedPointSchema,
    HestonCalibrateRequest,
    HestonCalibrateResponse,
    HestonCfResponse,
    HestonMcConvergencePointSchema,
    HestonMcResponse,
    HestonParamsSchema,
    HestonPriceRequest,
    HestonPriceResponse,
    KupiecTestSchema,
    ModelBenchmarkRowSchema,
    OptionChainContractWithIvSchema,
    OptionChainInspectResponse,
    RollingBacktestPointSchema,
    RollingBacktestRequest,
    RollingBacktestResponse,
    SsviCalibrateRequest,
)
from app.services.american.longstaff_schwartz import price_american_longstaff_schwartz
from app.services.benchmarks.compare import run_cross_model_benchmark
from app.services.data.datasets import extract_option_chain_ivs
from app.services.data.repository import (
    get_dataset_by_id,
    get_experiment_by_id,
    list_experiments,
    record_calculation,
    save_experiment,
)
from app.services.heston.calibration import (
    HestonQuoteInput,
    calibrate_heston,
    generate_synthetic_heston_quotes,
)
from app.services.heston.model import HestonParams, price_heston_cf, price_heston_mc
from app.services.monte_carlo.pricer import price_monte_carlo_european
from app.services.pde.crank_nicolson import price_pde_crank_nicolson
from app.services.portfolio.risk_engine import PortfolioPositionInput
from app.services.risk.backtesting import run_rolling_var_backtest
from app.services.surfaces.ssvi import SsviFitResult, calibrate_joint_ssvi

phase3_router = APIRouter()


def serialize_ssvi_fit(res: SsviFitResult) -> SsviFitResponse:
    return SsviFitResponse(
        params=SsviParamsSchema(**asdict(res.params)),
        constrained_mode=res.constrained_mode,
        converged=res.converged,
        optimizer_status=res.optimizer_status,
        optimizer_message=res.optimizer_message,
        iterations=res.iterations,
        rmse_total_variance=res.rmse_total_variance,
        rmse_iv=res.rmse_iv,
        max_abs_iv_error=res.max_abs_iv_error,
        points=[SsviPointResidualSchema(**asdict(p)) for p in res.points],
        slice_diagnostics=[SsviSliceDiagnosticsSchema(**asdict(d)) for d in res.slice_diagnostics],
        arbitrage_report=SsviArbitrageReportSchema(**asdict(res.arbitrage_report)),
        assumptions=res.assumptions,
    )


# --- Part 2: Standalone Joint SSVI ---
@phase3_router.post("/surfaces/ssvi-fit", response_model=SsviFitResponse, tags=["IV Surfaces & SVI"])
def calibrate_ssvi(payload: SsviCalibrateRequest) -> SsviFitResponse:
    obs = [(o.maturity_years, o.strike, o.observed_iv) for o in payload.observations]
    try:
        res = calibrate_joint_ssvi(
            observations=obs,
            spot=payload.spot,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            enforce_sufficient_conditions=payload.enforce_sufficient_conditions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return serialize_ssvi_fit(res)


# --- Part 3: Heston Stochastic Volatility ---
@phase3_router.post("/heston/price", response_model=HestonPriceResponse, tags=["Heston Stochastic Vol"])
def price_heston(
    payload: HestonPriceRequest, db: Session = Depends(get_db)
) -> HestonPriceResponse:
    hp = HestonParams(**payload.params.model_dump())
    try:
        cf = price_heston_cf(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            params=hp,
            option_type=payload.option_type,
        )
        mc = (
            price_heston_mc(
                spot=payload.spot,
                strike=payload.strike,
                time_to_maturity=payload.time_to_maturity,
                rate=payload.rate,
                dividend_yield=payload.dividend_yield,
                params=hp,
                option_type=payload.option_type,
                paths=payload.mc_paths,
                steps=payload.mc_steps,
                seed=payload.seed,
            )
            if payload.run_monte_carlo
            else None
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="heston",
        title=f"Heston {payload.option_type.upper()} (S={payload.spot}, K={payload.strike})",
        summary=f"CF={cf.price:.4f}" + (f" | MC={mc.price:.4f}±{mc.standard_error:.4f}" if mc else ""),
        parameters=payload.model_dump(),
        result={"cf_price": cf.price, "mc_price": mc.price if mc else None},
    )
    return HestonPriceResponse(
        params=payload.params,
        characteristic_function=HestonCfResponse(**asdict(cf)),
        monte_carlo=HestonMcResponse(
            **{
                **asdict(mc),
                "convergence_series": [
                    HestonMcConvergencePointSchema(**asdict(c)) for c in mc.convergence_series
                ],
            }
        )
        if mc
        else None,
    )


@phase3_router.post("/heston/calibrate", response_model=HestonCalibrateResponse, tags=["Heston Stochastic Vol"])
def calibrate_heston_endpoint(
    payload: HestonCalibrateRequest, db: Session = Depends(get_db)
) -> HestonCalibrateResponse:
    is_synthetic = payload.use_synthetic_demo
    spot, rate, div = payload.spot, payload.rate, payload.dividend_yield

    if payload.dataset_id is not None:
        rec = get_dataset_by_id(db, payload.dataset_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Dataset {payload.dataset_id} not found.")
        if rec.dataset_type != "option_chain":
            raise HTTPException(status_code=422, detail="Heston dataset_id must reference an option_chain dataset.")
        rows = json.loads(rec.observations_json)
        if payload.underlying:
            rows = [r for r in rows if r["underlying"] == payload.underlying.strip().upper()]
        if payload.observation_date:
            rows = [r for r in rows if r["observation_date"] == payload.observation_date.strip()]
        if len(rows) < 5:
            raise HTTPException(status_code=422, detail="Selected slice has fewer than 5 contracts for Heston calibration.")
        spot = float(rows[0]["spot"])
        rate = float(rows[0]["rate"])
        div = float(rows[0]["dividend_yield"])
        is_synthetic = rec.is_synthetic
        quotes = [
            HestonQuoteInput(
                strike=float(r["strike"]),
                maturity_years=float(r["maturity_years"]),
                market_price=float(r["selected_price"]),
                option_type=r["option_type"],
            )
            for r in rows[:40]
        ]
    elif payload.quotes:
        quotes = [HestonQuoteInput(**q.model_dump()) for q in payload.quotes]
        is_synthetic = False
    else:
        quotes = generate_synthetic_heston_quotes(spot=spot, rate=rate, dividend_yield=div)
        is_synthetic = True

    guess = HestonParams(**payload.initial_guess.model_dump()) if payload.initial_guess else None
    try:
        res = calibrate_heston(
            quotes=quotes,
            spot=spot,
            rate=rate,
            dividend_yield=div,
            initial_guess=guess,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return HestonCalibrateResponse(
        is_synthetic=is_synthetic,
        params=HestonParamsSchema(**asdict(res.params)),
        feller_satisfied=res.feller_satisfied,
        feller_ratio=res.feller_ratio,
        converged=res.converged,
        optimizer_status=res.optimizer_status,
        optimizer_message=res.optimizer_message,
        iterations=res.iterations,
        rmse_price=res.rmse_price,
        rmse_iv=res.rmse_iv,
        max_abs_price_error=res.max_abs_price_error,
        runtime_ms=res.runtime_ms,
        points=[HestonCalibratedPointSchema(**asdict(p)) for p in res.points],
        notes=res.notes,
    )


# --- Part 4: Multi-Asset Option-Chain Inspector ---
@phase3_router.get(
    "/datasets/option-chain/{dataset_id}/inspect",
    response_model=OptionChainInspectResponse,
    tags=["Datasets & Volatility"],
)
def inspect_option_chain_dataset(
    dataset_id: int,
    underlying: str | None = None,
    observation_date: str | None = None,
    extract_iv: bool = True,
    limit: int = 200,
    db: Session = Depends(get_db),
) -> OptionChainInspectResponse:
    rec = get_dataset_by_id(db, dataset_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Dataset {dataset_id} not found.")
    if rec.dataset_type != "option_chain":
        raise HTTPException(status_code=422, detail=f"Dataset {dataset_id} is '{rec.dataset_type}', expected 'option_chain'.")

    all_rows = json.loads(rec.observations_json)
    underlyings = sorted({str(r["underlying"]) for r in all_rows})
    obs_dates = sorted({str(r["observation_date"]) for r in all_rows})
    counts: dict[str, int] = {}
    for r in all_rows:
        sym = str(r["underlying"])
        counts[sym] = counts.get(sym, 0) + 1

    filtered = all_rows
    if underlying:
        u_clean = underlying.strip().upper()
        filtered = [r for r in filtered if str(r["underlying"]).upper() == u_clean]
    if observation_date:
        d_clean = observation_date.strip()
        filtered = [r for r in filtered if str(r["observation_date"]) == d_clean]

    sliced = filtered[: max(1, min(limit, 500))]
    enriched = (
        extract_option_chain_ivs(sliced)
        if extract_iv
        else [{**r, "implied_volatility": None, "iv_converged": False, "iv_error": None} for r in sliced]
    )
    valid_iv_count = sum(1 for row in enriched if row["iv_converged"])

    return OptionChainInspectResponse(
        dataset_id=rec.id,
        name=rec.name,
        data_mode=rec.data_mode,
        is_synthetic=rec.is_synthetic,
        sha256_checksum=rec.sha256_checksum,
        underlyings=underlyings,
        observation_dates=obs_dates,
        underlying_counts=counts,
        total_contracts=len(all_rows),
        filtered_contracts=len(filtered),
        valid_iv_count=valid_iv_count,
        contracts=[OptionChainContractWithIvSchema(**row) for row in enriched],
    )


# --- Part 5: Rolling VaR & ES Backtesting ---
@phase3_router.post(
    "/risk/backtest",
    response_model=RollingBacktestResponse,
    tags=["VaR & Expected Shortfall"],
)
def backtest_var_es(
    payload: RollingBacktestRequest, db: Session = Depends(get_db)
) -> RollingBacktestResponse:
    positions = [
        PortfolioPositionInput(
            position_id=str(p.get("position_id", f"P{idx + 1}")),
            underlying=str(p.get("underlying", "EQ_A")),
            instrument_type=p["instrument_type"],
            side=p["side"],
            quantity=float(p["quantity"]),
            multiplier=float(p.get("multiplier", 100.0)),
            spot=float(p["spot"]),
            strike=float(p["strike"]) if p.get("strike") is not None else None,
            time_to_maturity=float(p.get("time_to_maturity", 0.0)),
            volatility=float(p.get("volatility", 0.25)),
            rate=float(p.get("rate", 0.05)),
            dividend_yield=float(p.get("dividend_yield", 0.0)),
        )
        for idx, p in enumerate(payload.positions)
    ]

    dates = payload.dates
    log_rets = payload.log_returns

    if payload.dataset_id is not None:
        rec = get_dataset_by_id(db, payload.dataset_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Dataset {payload.dataset_id} not found.")
        if rec.dataset_type != "historical_prices":
            raise HTTPException(status_code=422, detail="Backtest dataset_id must be a historical_prices dataset.")
        rows = json.loads(rec.observations_json)
        prices = np.array([float(r["price"]) for r in rows], dtype=np.float64)
        log_rets = np.log(prices[1:] / prices[:-1]).tolist()
        dates = [str(r["date"]) for r in rows[1:]]

    if not log_rets:
        raise HTTPException(status_code=422, detail="Provide either dataset_id or log_returns for VaR backtesting.")

    try:
        res = run_rolling_var_backtest(
            positions=positions,
            log_returns=log_rets,
            dates=dates,
            confidence_level=payload.confidence_level,
            lookback_window=payload.lookback_window,
            method=payload.method,
            mc_simulations=payload.mc_simulations,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return RollingBacktestResponse(
        method=res.method,
        confidence_level=res.confidence_level,
        lookback_window=res.lookback_window,
        total_returns=res.total_returns,
        tested_observations=res.tested_observations,
        portfolio_value=res.portfolio_value,
        kupiec=KupiecTestSchema(**asdict(res.kupiec)),
        christoffersen=ChristoffersenTestSchema(**asdict(res.christoffersen)),
        es_diagnostics=EsBacktestDiagnosticsSchema(**asdict(res.es_diagnostics)),
        timeline=[RollingBacktestPointSchema(**asdict(pt)) for pt in res.timeline],
        methodology_notes=res.methodology_notes,
    )


# --- Part 6: Cross-Model Benchmark ---
@phase3_router.post(
    "/benchmarks/compare",
    response_model=CrossModelBenchmarkResponse,
    tags=["Cross-Model Benchmarks"],
)
def run_benchmark(
    payload: CrossModelBenchmarkRequest, db: Session = Depends(get_db)
) -> CrossModelBenchmarkResponse:
    try:
        res = run_cross_model_benchmark(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
            crr_steps=payload.crr_steps,
            mc_paths=payload.mc_paths,
            mc_steps=payload.mc_steps,
            pde_spot_steps=payload.pde_spot_steps,
            pde_time_steps=payload.pde_time_steps,
            heston_kappa=payload.heston_kappa,
            heston_theta=payload.heston_theta,
            heston_xi=payload.heston_xi,
            heston_rho=payload.heston_rho,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="benchmark",
        title=f"Cross-Model Benchmark {payload.option_type.upper()} (S={payload.spot}, K={payload.strike})",
        summary=f"BSM={res.bsm_european_price:.4f} | CRR-Am={res.crr_american_price:.4f} | Heston={res.heston_cf_price:.4f}",
        parameters=payload.model_dump(),
        result={"bsm": res.bsm_european_price, "crr_american": res.crr_american_price, "heston_cf": res.heston_cf_price},
    )
    return CrossModelBenchmarkResponse(
        option_type=res.option_type,
        bsm_european_price=res.bsm_european_price,
        crr_american_price=res.crr_american_price,
        heston_cf_price=res.heston_cf_price,
        rows=[ModelBenchmarkRowSchema(**asdict(r)) for r in res.rows],
        compatibility_notes=res.compatibility_notes,
    )


# --- Part 7: Experiment Export & Reproduction ---
@phase3_router.get("/experiments/export", tags=["Research Experiments"])
def export_experiments(format: str = "json", db: Session = Depends(get_db)) -> Response:
    recs = list_experiments(db, limit=200)
    if format.lower() == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(
            [
                "id",
                "name",
                "category",
                "model",
                "software_version",
                "seed",
                "runtime_ms",
                "dataset_id",
                "dataset_checksum",
                "parameters_json",
                "results_json",
                "created_at",
            ]
        )
        for r in recs:
            writer.writerow(
                [
                    r.id,
                    r.name,
                    r.category,
                    r.model,
                    r.software_version,
                    r.seed,
                    r.runtime_ms,
                    r.dataset_id,
                    r.dataset_checksum,
                    r.parameters_json,
                    r.results_json,
                    r.created_at.isoformat(),
                ]
            )
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="volt_experiments.csv"'},
        )

    payload = [
        {
            "id": r.id,
            "name": r.name,
            "category": r.category,
            "model": r.model,
            "software_version": r.software_version,
            "seed": r.seed,
            "runtime_ms": r.runtime_ms,
            "dataset_id": r.dataset_id,
            "dataset_checksum": r.dataset_checksum,
            "parameters": json.loads(r.parameters_json),
            "results": json.loads(r.results_json),
            "diagnostics": json.loads(r.diagnostics_json),
            "warnings": json.loads(r.warnings_json),
            "created_at": r.created_at.isoformat(),
        }
        for r in recs
    ]
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="volt_experiments.json"'},
    )


@phase3_router.post(
    "/experiments/{experiment_id}/reproduce",
    response_model=ExperimentSchema,
    tags=["Research Experiments"],
)
def reproduce_experiment(
    experiment_id: int, db: Session = Depends(get_db)
) -> ExperimentSchema:
    orig = get_experiment_by_id(db, experiment_id)
    if orig is None:
        raise HTTPException(status_code=404, detail=f"Experiment {experiment_id} not found.")

    params = json.loads(orig.parameters_json)
    seed = orig.seed if orig.seed is not None else 42
    t0 = time.perf_counter()

    try:
        if orig.category == "monte_carlo":
            mc = price_monte_carlo_european(
                spot=float(params["spot"]),
                strike=float(params["strike"]),
                time_to_maturity=float(params["time_to_maturity"]),
                rate=float(params["rate"]),
                dividend_yield=float(params.get("dividend_yield", 0.0)),
                volatility=float(params["volatility"]),
                option_type=params.get("option_type", "call"),
                paths=int(params["paths"]),
                steps=int(params["steps"]),
                seed=seed,
            )
            results = {
                "bsm_benchmark": mc.bsm_benchmark,
                "standard_price": mc.standard.price,
                "antithetic_price": mc.antithetic.price,
                "control_variate_price": mc.control_variate.price,
                "cv_var_reduction": mc.control_variate.variance_reduction_ratio,
            }
            diagnostics = {"reproduced_from_id": orig.id}
        elif orig.category == "lsmc_american":
            lsmc = price_american_longstaff_schwartz(
                spot=float(params["spot"]),
                strike=float(params["strike"]),
                time_to_maturity=float(params["time_to_maturity"]),
                rate=float(params["rate"]),
                dividend_yield=float(params.get("dividend_yield", 0.0)),
                volatility=float(params["volatility"]),
                option_type=params.get("option_type", "put"),
                paths=int(params["paths"]),
                steps=int(params["steps"]),
                basis=params.get("basis", "laguerre"),
                degree=int(params.get("degree", 3)),
                seed=seed,
            )
            results = {
                "lsmc_price": lsmc.price,
                "standard_error": lsmc.standard_error,
                "crr_american_benchmark": lsmc.crr_american_benchmark,
                "bsm_european_benchmark": lsmc.bsm_european_benchmark,
            }
            diagnostics = {"reproduced_from_id": orig.id}
        elif orig.category == "pde_pricing":
            pde = price_pde_crank_nicolson(
                spot=float(params["spot"]),
                strike=float(params["strike"]),
                time_to_maturity=float(params["time_to_maturity"]),
                rate=float(params["rate"]),
                dividend_yield=float(params.get("dividend_yield", 0.0)),
                volatility=float(params["volatility"]),
                option_type=params.get("option_type", "call"),
                exercise_style=params.get("exercise_style", "european"),
                spot_steps=int(params["spot_steps"]),
                time_steps=int(params["time_steps"]),
            )
            results = {
                "pde_price": pde.price,
                "bsm_european": pde.bsm_european_benchmark,
                "crr_benchmark": pde.crr_benchmark,
                "error_vs_crr": pde.error_vs_crr,
            }
            diagnostics = {"reproduced_from_id": orig.id, "grid_peclet_max": pde.grid_peclet_max}
        elif orig.category == "heston":
            hp_src = params.get("params") if isinstance(params.get("params"), dict) else params
            hp = HestonParams(
                v0=float(hp_src["v0"]),
                kappa=float(hp_src["kappa"]),
                theta=float(hp_src["theta"]),
                xi=float(hp_src["xi"]),
                rho=float(hp_src["rho"]),
            )
            cf = price_heston_cf(
                spot=float(params["spot"]),
                strike=float(params["strike"]),
                time_to_maturity=float(params["time_to_maturity"]),
                rate=float(params["rate"]),
                dividend_yield=float(params.get("dividend_yield", 0.0)),
                params=hp,
                option_type=params.get("option_type", "call"),
            )
            results = {"cf_price": cf.price, "bsm_equiv_price": cf.bsm_equiv_atm_vol_price}
            diagnostics = {"reproduced_from_id": orig.id, "feller_satisfied": cf.feller_satisfied}
        elif orig.category == "cross_benchmark":
            bm = run_cross_model_benchmark(
                spot=float(params["spot"]),
                strike=float(params["strike"]),
                time_to_maturity=float(params["time_to_maturity"]),
                rate=float(params["rate"]),
                dividend_yield=float(params.get("dividend_yield", 0.0)),
                volatility=float(params["volatility"]),
                option_type=params.get("option_type", "put"),
                seed=seed,
            )
            results = {
                "bsm_european": bm.bsm_european_price,
                "crr_american": bm.crr_american_price,
                "heston_cf": bm.heston_cf_price,
            }
            diagnostics = {"reproduced_from_id": orig.id}
        else:
            raise HTTPException(
                status_code=422,
                detail=f"Automated reproduction is not supported for category '{orig.category}'.",
            )
    except (KeyError, TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail=f"Experiment parameters are incomplete or invalid for automated reproduction: {exc}",
        ) from exc

    runtime_ms = (time.perf_counter() - t0) * 1000.0
    saved = save_experiment(
        db=db,
        name=f"{orig.name} [Reproduced #{orig.id}]",
        category=orig.category,
        model=orig.model,
        parameters=params,
        results=results,
        diagnostics=diagnostics,
        warnings=json.loads(orig.warnings_json),
        dataset_id=orig.dataset_id,
        seed=orig.seed,
        runtime_ms=runtime_ms,
    )
    return ExperimentSchema(
        id=saved.id,
        name=saved.name,
        category=saved.category,
        model=saved.model,
        parameters=json.loads(saved.parameters_json),
        dataset_id=saved.dataset_id,
        dataset_checksum=saved.dataset_checksum,
        results=json.loads(saved.results_json),
        diagnostics=json.loads(saved.diagnostics_json),
        warnings=json.loads(saved.warnings_json),
        software_version=saved.software_version,
        seed=saved.seed,
        runtime_ms=saved.runtime_ms,
        created_at=saved.created_at.isoformat(),
    )
