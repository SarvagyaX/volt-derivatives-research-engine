import json
from dataclasses import asdict

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.phase2_routes import phase2_router
from app.api.phase3_routes import phase3_router
from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.api import (
    BinomialRequest,
    BinomialResponse,
    BlackScholesRequest,
    BlackScholesResponse,
    ComparePricingRequest,
    ComparePricingResponse,
    ConvergencePointSchema,
    DatasetDetailSchema,
    DatasetMetadataSchema,
    GreekSensitivityPointSchema,
    GreeksRequest,
    GreeksResponse,
    HealthResponse,
    HistoricalVolatilityRequest,
    HistoricalVolatilityResponse,
    ImpliedVolatilityRequest,
    ImpliedVolatilityResponse,
    NumericalGreeksSchema,
    OverviewSummaryResponse,
    PayoffPointSchema,
    PriceObservationSchema,
    PriceVolatilityPointSchema,
    ReadyResponse,
    RecentCalculationSchema,
    RollingWindowSummarySchema,
    SampleScenarioSchema,
    StrategyLegSchema,
    StrategyPayoffRequest,
    StrategyPayoffResponse,
    StrategyPresetSchema,
    StrategyPresetsResponse,
    SyntheticDatasetRequest,
    VolatilitySeriesPointSchema,
)
from app.services.analytics.payoff import (
    StrategyLeg,
    StrategyPreset,
    analyze_strategy_payoff,
    build_preset_legs,
)
from app.services.analytics.volatility import PriceObservation, compute_historical_volatility
from app.services.data.datasets import generate_synthetic_demo_dataset, parse_and_validate_csv
from app.services.data.repository import (
    count_datasets,
    get_dataset_by_id,
    list_datasets,
    list_recent_calculations,
    record_calculation,
    save_dataset,
    to_dataset_metadata,
)
from app.services.greeks.analytical import (
    calculate_greeks,
    calculate_numerical_greeks,
    generate_greek_sensitivity_curve,
)
from app.services.implied_volatility.solver import solve_implied_volatility
from app.services.pricing.binomial import price_binomial_crr
from app.services.pricing.black_scholes import price_black_scholes
from app.services.pricing.comparison import compare_pricing_models

router = APIRouter()

SAMPLE_SCENARIOS: list[SampleScenarioSchema] = [
    SampleScenarioSchema(
        id="atm-equity-call",
        label="ATM Equity Call (Synthetic Reference)",
        description="Reference ATM 1Y European/American call with 2.0% dividend yield.",
        is_synthetic=True,
        spot=100.0,
        strike=100.0,
        time_to_maturity=1.0,
        rate=0.05,
        dividend_yield=0.02,
        volatility=0.25,
        option_type="call",
    ),
    SampleScenarioSchema(
        id="itm-american-put",
        label="Deep ITM Put — Early Exercise Study (Synthetic)",
        description="Illustrates positive American early exercise premium under positive interest rates.",
        is_synthetic=True,
        spot=82.0,
        strike=100.0,
        time_to_maturity=1.0,
        rate=0.07,
        dividend_yield=0.0,
        volatility=0.22,
        option_type="put",
    ),
    SampleScenarioSchema(
        id="high-div-call",
        label="High-Dividend Call (Synthetic)",
        description="Demonstrates dividend yield impact on BSM call value and early exercise.",
        is_synthetic=True,
        spot=120.0,
        strike=100.0,
        time_to_maturity=0.75,
        rate=0.02,
        dividend_yield=0.08,
        volatility=0.20,
        option_type="call",
    ),
]


@router.get("/health", response_model=HealthResponse, tags=["System"])
def health_check() -> HealthResponse:
    """Return service health and configuration summary."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.env,
    )


@router.get("/ready", response_model=ReadyResponse, tags=["System"])
def readiness_check(db: Session = Depends(get_db)) -> ReadyResponse:
    """Verify database connectivity before serving traffic."""
    settings = get_settings()
    dialect = db.bind.dialect.name if db.bind is not None else "unknown"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database readiness check failed.",
        ) from exc
    return ReadyResponse(
        status="ready",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.env,
        database_dialect=dialect,
    )


@router.get("/overview", response_model=OverviewSummaryResponse, tags=["System"])
def get_overview(db: Session = Depends(get_db)) -> OverviewSummaryResponse:
    """Return engine status, sample scenarios, and persisted recent calculations."""
    settings = get_settings()
    return OverviewSummaryResponse(
        engine_status="operational",
        version=settings.app_version,
        supported_models=[
            "Black-Scholes-Merton (Dividend-Adjusted European)",
            "Cox-Ross-Rubinstein Binomial Tree (European & American)",
            "Analytical & Finite-Difference BSM Greeks",
            "Implied Volatility Solver (Safeguarded Newton-Raphson + Brent Fallback)",
            "Multi-Leg Strategy Payoff & Net P/L Engine",
            "Historical Log-Return & Rolling Volatility Analyzer",
            "Implied Volatility Surface (Raw SVI & Joint Constrained SSVI + Arbitrage Checks)",
            "Heston Stochastic Volatility (Characteristic Function, Full-Truncation MC & Calibration)",
            "Monte Carlo GBM Pricing (Standard, Antithetic, Control Variate)",
            "Longstaff-Schwartz American Monte Carlo (LSMC)",
            "Crank-Nicolson Finite-Difference PDE Solver (+ PSOR American)",
            "Multi-Position Portfolio Greeks, Stress Matrix & Scenario Engine",
            "Historical, Parametric & MC VaR / ES + Kupiec & Christoffersen Backtesting",
            "Cross-Model Benchmark & Immutable Experiment Registry",
        ],
        datasets_count=count_datasets(db),
        recent_calculations=list_recent_calculations(db, limit=8),
        sample_scenarios=SAMPLE_SCENARIOS,
    )


@router.get("/calculations/recent", response_model=list[RecentCalculationSchema], tags=["System"])
def get_recent_calculations(db: Session = Depends(get_db)) -> list[RecentCalculationSchema]:
    """Return the most recent persisted research calculations."""
    return list_recent_calculations(db, limit=15)


@router.post("/pricing/black-scholes", response_model=BlackScholesResponse, tags=["Pricing"])
def calculate_black_scholes(payload: BlackScholesRequest, db: Session = Depends(get_db)) -> BlackScholesResponse:
    """Price a European option using the dividend-adjusted Black-Scholes-Merton formula."""
    try:
        res = price_black_scholes(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = BlackScholesResponse(
        option_type=res.option_type,
        price=res.price,
        d1=res.d1,
        d2=res.d2,
        nd1=res.nd1,
        nd2=res.nd2,
        discounted_spot=res.discounted_spot,
        discounted_strike=res.discounted_strike,
        intrinsic_value=res.intrinsic_value,
        time_value=res.time_value,
        boundary_case=res.boundary_case,
    )
    record_calculation(
        db=db,
        category="pricing",
        title=f"BSM {payload.option_type.upper()} (S={payload.spot}, K={payload.strike})",
        summary=f"Price={res.price:.4f} | T={payload.time_to_maturity}y | sigma={payload.volatility:.2%}",
        parameters=payload.model_dump(),
        result={"price": res.price},
    )
    return response


@router.post("/pricing/binomial", response_model=BinomialResponse, tags=["Pricing"])
def calculate_binomial(payload: BinomialRequest, db: Session = Depends(get_db)) -> BinomialResponse:
    """Price a European or American option using a Cox-Ross-Rubinstein binomial tree."""
    try:
        res = price_binomial_crr(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
            exercise_style=payload.exercise_style,
            steps=payload.steps,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = BinomialResponse(
        option_type=res.option_type,
        exercise_style=res.exercise_style,
        price=res.price,
        steps=res.steps,
        dt=res.dt,
        u=res.u,
        d=res.d,
        risk_neutral_prob=res.risk_neutral_prob,
        early_exercise_nodes=res.early_exercise_nodes,
        early_exercise_optimal=res.early_exercise_optimal,
        intrinsic_value=res.intrinsic_value,
        time_value=res.time_value,
        tree_delta=res.tree_delta,
        boundary_case=res.boundary_case,
    )
    record_calculation(
        db=db,
        category="pricing",
        title=f"CRR {payload.exercise_style.title()} {payload.option_type.upper()} (N={payload.steps})",
        summary=f"Price={res.price:.4f} | S={payload.spot}, K={payload.strike}, T={payload.time_to_maturity}y",
        parameters=payload.model_dump(),
        result={"price": res.price, "early_exercise_optimal": res.early_exercise_optimal},
    )
    return response


@router.post("/pricing/compare", response_model=ComparePricingResponse, tags=["Pricing"])
def compare_models(payload: ComparePricingRequest, db: Session = Depends(get_db)) -> ComparePricingResponse:
    """Compare Black-Scholes-Merton against European and American CRR binomial pricing."""
    try:
        res = compare_pricing_models(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
            steps=payload.steps,
            convergence_steps=payload.convergence_steps,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = ComparePricingResponse(
        black_scholes_european_price=res.black_scholes_european_price,
        binomial_european_price=res.binomial_european_price,
        binomial_american_price=res.binomial_american_price,
        european_model_difference=res.european_model_difference,
        european_relative_difference_pct=res.european_relative_difference_pct,
        american_early_exercise_premium=res.american_early_exercise_premium,
        steps=res.steps,
        convergence_series=[ConvergencePointSchema(**asdict(pt)) for pt in res.convergence_series],
        assumptions=res.assumptions,
        notes=res.notes,
    )
    record_calculation(
        db=db,
        category="pricing_comparison",
        title=f"Model Comparison {payload.option_type.upper()} (S={payload.spot}, K={payload.strike})",
        summary=(
            f"BSM={res.black_scholes_european_price:.4f} | "
            f"CRR-Euro={res.binomial_european_price:.4f} | "
            f"CRR-Amer={res.binomial_american_price:.4f}"
        ),
        parameters=payload.model_dump(),
        result={
            "bsm": res.black_scholes_european_price,
            "crr_euro": res.binomial_european_price,
            "crr_amer": res.binomial_american_price,
        },
    )
    return response


@router.post("/greeks/calculate", response_model=GreeksResponse, tags=["Greeks"])
def compute_greeks(payload: GreeksRequest, db: Session = Depends(get_db)) -> GreeksResponse:
    """Compute analytical BSM Greeks, finite-difference check, and sensitivity curve."""
    try:
        bsm = price_black_scholes(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
        )
        g = calculate_greeks(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
        )
        num_check = (
            calculate_numerical_greeks(
                spot=payload.spot,
                strike=payload.strike,
                time_to_maturity=payload.time_to_maturity,
                rate=payload.rate,
                dividend_yield=payload.dividend_yield,
                volatility=payload.volatility,
                option_type=payload.option_type,
            )
            if payload.include_numerical_check
            else None
        )

        # Determine clean default sweep bounds if not specified
        if payload.sweep_axis == "spot":
            s_min = payload.sweep_min or max(payload.spot * 0.6, 0.01)
            s_max = payload.sweep_max or payload.spot * 1.4
        elif payload.sweep_axis == "volatility":
            s_min = payload.sweep_min or 0.05
            s_max = payload.sweep_max or max(0.80, payload.volatility * 2.0)
        else:
            s_min = payload.sweep_min or 0.01
            s_max = payload.sweep_max or max(1.0, payload.time_to_maturity * 1.5)

        curve = generate_greek_sensitivity_curve(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
            sweep_axis=payload.sweep_axis,
            min_value=s_min,
            max_value=s_max,
            points=payload.sweep_points,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = GreeksResponse(
        option_type=g.option_type,
        theoretical_price=bsm.price,
        delta=g.delta,
        gamma=g.gamma,
        vega_per_1pct=g.vega_per_1pct,
        vega_per_unit=g.vega_per_unit,
        theta_daily=g.theta_daily,
        theta_annual=g.theta_annual,
        rho_per_1pct=g.rho_per_1pct,
        rho_per_unit=g.rho_per_unit,
        boundary_case=g.boundary_case,
        conventions=g.conventions,
        numerical_check=NumericalGreeksSchema(**asdict(num_check)) if num_check else None,
        sweep_axis=payload.sweep_axis,
        sensitivity_curve=[GreekSensitivityPointSchema(**asdict(pt)) for pt in curve],
    )
    record_calculation(
        db=db,
        category="greeks",
        title=f"Greeks {payload.option_type.upper()} (S={payload.spot}, K={payload.strike})",
        summary=f"Delta={g.delta:.4f} | Gamma={g.gamma:.4f} | Vega(1%)={g.vega_per_1pct:.4f}",
        parameters=payload.model_dump(),
        result={"delta": g.delta, "gamma": g.gamma, "vega_per_1pct": g.vega_per_1pct},
    )
    return response


@router.post(
    "/implied-volatility/solve",
    response_model=ImpliedVolatilityResponse,
    tags=["Implied Volatility"],
)
def solve_iv(payload: ImpliedVolatilityRequest, db: Session = Depends(get_db)) -> ImpliedVolatilityResponse:
    """Solve for BSM implied volatility from an observed option price."""
    try:
        res = solve_implied_volatility(
            market_price=payload.market_price,
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            option_type=payload.option_type,
            tolerance=payload.tolerance,
            max_iterations=payload.max_iterations,
            initial_guess=payload.initial_guess,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = ImpliedVolatilityResponse(
        implied_volatility=res.implied_volatility,
        converged=res.converged,
        method_used=res.method_used,
        iterations=res.iterations,
        pricing_error=res.pricing_error,
        tolerance=res.tolerance,
        lower_bound=res.lower_bound,
        upper_bound=res.upper_bound,
        failure_reason=res.failure_reason,
        price_vs_volatility_curve=[PriceVolatilityPointSchema(**asdict(pt)) for pt in res.price_vs_volatility_curve],
    )
    iv_str = f"{res.implied_volatility:.2%}" if res.implied_volatility is not None else "FAILED"
    record_calculation(
        db=db,
        category="implied_volatility",
        title=f"IV Solver {payload.option_type.upper()} (Price={payload.market_price})",
        summary=f"IV={iv_str} | Method={res.method_used} | Iters={res.iterations}",
        parameters=payload.model_dump(),
        result={"converged": res.converged, "implied_volatility": res.implied_volatility},
    )
    return response


@router.get("/strategies/presets", response_model=StrategyPresetsResponse, tags=["Strategies"])
def get_strategy_presets(spot: float = 100.0, multiplier: float = 100.0) -> StrategyPresetsResponse:
    """Return leg templates for all supported Phase 1 option strategies."""
    if spot <= 0 or multiplier <= 0:
        raise HTTPException(status_code=422, detail="spot and multiplier must be strictly positive.")
    preset_ids: list[StrategyPreset] = [
        "long_call",
        "short_call",
        "long_put",
        "short_put",
        "covered_call",
        "protective_put",
        "bull_call_spread",
        "bear_put_spread",
        "long_straddle",
        "long_strangle",
        "iron_condor",
    ]
    items: list[StrategyPresetSchema] = []
    for pid in preset_ids:
        name, legs = build_preset_legs(pid, spot=spot, multiplier=multiplier)
        items.append(
            StrategyPresetSchema(
                preset_id=pid,
                strategy_name=name,
                legs=[StrategyLegSchema(**asdict(leg)) for leg in legs],
            )
        )
    return StrategyPresetsResponse(presets=items)


@router.post("/strategies/payoff", response_model=StrategyPayoffResponse, tags=["Strategies"])
def compute_strategy_payoff(payload: StrategyPayoffRequest, db: Session = Depends(get_db)) -> StrategyPayoffResponse:
    """Compute expiration payoff, net P/L, breakevens, and max profit/loss for a strategy."""
    domain_legs = [
        StrategyLeg(
            instrument_type=leg.instrument_type,
            side=leg.side,
            quantity=leg.quantity,
            multiplier=leg.multiplier,
            strike=leg.strike,
            premium=leg.premium,
            entry_price=leg.entry_price,
        )
        for leg in payload.legs
    ]
    try:
        res = analyze_strategy_payoff(
            legs=domain_legs,
            min_spot=payload.min_spot,
            max_spot=payload.max_spot,
            points=payload.points,
            strategy_name=payload.strategy_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = StrategyPayoffResponse(
        strategy_name=res.strategy_name,
        legs=payload.legs,
        net_option_premium=res.net_option_premium,
        premium_cashflow_label=res.premium_cashflow_label,
        breakeven_points=res.breakeven_points,
        max_profit=res.max_profit,
        max_loss=res.max_loss,
        is_max_profit_unbounded=res.is_max_profit_unbounded,
        is_max_loss_unbounded=res.is_max_loss_unbounded,
        curve=[PayoffPointSchema(**asdict(pt)) for pt in res.curve],
        notes=res.notes,
    )
    record_calculation(
        db=db,
        category="strategy",
        title=f"Strategy: {res.strategy_name} ({len(payload.legs)} legs)",
        summary=f"{res.premium_cashflow_label}: {res.net_option_premium:+.2f} | BE={res.breakeven_points}",
        parameters={"strategy_name": payload.strategy_name, "legs_count": len(payload.legs)},
        result={"breakeven_points": res.breakeven_points, "net_premium": res.net_option_premium},
    )
    return response


@router.post("/datasets/upload", response_model=DatasetMetadataSchema, tags=["Datasets & Volatility"])
async def upload_dataset_csv(
    file: UploadFile = File(...),
    source_description: str = Form("User-uploaded CSV historical price series"),
    db: Session = Depends(get_db),
) -> DatasetMetadataSchema:
    """Upload and strictly validate a CSV historical price series, recording SHA-256 checksum."""
    raw_bytes = await file.read()
    settings = get_settings()
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded CSV exceeds maximum allowed size ({settings.max_upload_bytes // (1024 * 1024)} MB).",
        )
    filename = file.filename or "uploaded_prices.csv"
    try:
        parsed = parse_and_validate_csv(
            raw_bytes=raw_bytes,
            filename=filename,
            source_description=source_description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    saved = save_dataset(db, parsed)
    return to_dataset_metadata(saved)


@router.post("/datasets/synthetic", response_model=DatasetMetadataSchema, tags=["Datasets & Volatility"])
def create_synthetic_dataset(payload: SyntheticDatasetRequest, db: Session = Depends(get_db)) -> DatasetMetadataSchema:
    """Generate and persist a clearly labelled synthetic GBM demonstration dataset."""
    try:
        parsed = generate_synthetic_demo_dataset(
            regime=payload.regime,
            days=payload.days,
            initial_spot=payload.initial_spot,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    saved = save_dataset(db, parsed)
    return to_dataset_metadata(saved)


@router.get("/datasets", response_model=list[DatasetMetadataSchema], tags=["Datasets & Volatility"])
def get_datasets(dataset_type: str | None = None, db: Session = Depends(get_db)) -> list[DatasetMetadataSchema]:
    """List persisted user-imported and synthetic demonstration datasets."""
    return list_datasets(db, dataset_type=dataset_type)


@router.get(
    "/datasets/{dataset_id}",
    response_model=DatasetDetailSchema,
    tags=["Datasets & Volatility"],
)
def get_dataset_detail(dataset_id: int, db: Session = Depends(get_db)) -> DatasetDetailSchema:
    """Return metadata and full validated observation series for a dataset."""
    record = get_dataset_by_id(db, dataset_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Dataset {dataset_id} not found.")
    if record.dataset_type != "historical_prices":
        raise HTTPException(
            status_code=422,
            detail=f"Dataset {dataset_id} has type '{record.dataset_type}'; use /datasets/option-chain/{dataset_id}/inspect for option chains.",
        )
    meta = to_dataset_metadata(record)
    obs = [PriceObservationSchema(**item) for item in json.loads(record.observations_json)]
    return DatasetDetailSchema(**meta.model_dump(), observations=obs)


@router.post(
    "/volatility/historical",
    response_model=HistoricalVolatilityResponse,
    tags=["Datasets & Volatility"],
)
def compute_volatility(
    payload: HistoricalVolatilityRequest, db: Session = Depends(get_db)
) -> HistoricalVolatilityResponse:
    """Compute historical log-return volatility and rolling realized volatility curves."""
    dataset_meta: DatasetMetadataSchema | None = None
    if payload.dataset_id is not None:
        record = get_dataset_by_id(db, payload.dataset_id)
        if record is None:
            raise HTTPException(status_code=404, detail=f"Dataset {payload.dataset_id} not found.")
        if record.dataset_type != "historical_prices":
            raise HTTPException(
                status_code=422,
                detail=f"Dataset {payload.dataset_id} is '{record.dataset_type}'; historical volatility requires a 'historical_prices' dataset.",
            )
        dataset_meta = to_dataset_metadata(record)
        raw_obs = json.loads(record.observations_json)
        observations = [PriceObservation(date=item["date"], price=float(item["price"])) for item in raw_obs]
    else:
        assert payload.observations is not None
        observations = [PriceObservation(date=item.date, price=item.price) for item in payload.observations]

    try:
        res = compute_historical_volatility(
            observations=observations,
            windows=payload.windows,
            annualization_factor=payload.annualization_factor,
            use_sample_std=payload.use_sample_std,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    response = HistoricalVolatilityResponse(
        dataset=dataset_meta,
        observations_count=res.observations_count,
        returns_count=res.returns_count,
        annualization_factor=res.annualization_factor,
        estimator=res.estimator,
        ddof=res.ddof,
        full_sample_daily_vol=res.full_sample_daily_vol,
        full_sample_annualized_vol=res.full_sample_annualized_vol,
        mean_daily_log_return=res.mean_daily_log_return,
        windows=res.windows,
        window_summaries=[RollingWindowSummarySchema(**asdict(ws)) for ws in res.window_summaries],
        series=[VolatilitySeriesPointSchema(**asdict(pt)) for pt in res.series],
        methodology_notes=res.methodology_notes,
    )
    ds_name = dataset_meta.name if dataset_meta else "Inline Series"
    record_calculation(
        db=db,
        category="volatility",
        title=f"Historical Vol: {ds_name}",
        summary=f"AnnVol={res.full_sample_annualized_vol:.2%} | Windows={res.windows} | N={res.observations_count}",
        parameters={"dataset_id": payload.dataset_id, "windows": res.windows},
        result={"annualized_vol": res.full_sample_annualized_vol},
    )
    return response


# Mount phase3_router before phase2_router so static /experiments/export precedes /experiments/{experiment_id}
router.include_router(phase3_router)
router.include_router(phase2_router)
