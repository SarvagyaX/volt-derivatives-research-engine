import json
from dataclasses import asdict

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.phase3_routes import serialize_ssvi_fit
from app.core.config import get_settings
from app.core.database import get_db
from app.models.entities import ExperimentRecord
from app.schemas.api import DatasetMetadataSchema
from app.schemas.phase2 import (
    BacktestDiagnosticsSchema,
    CalendarViolationSchema,
    CrankNicolsonRequest,
    CrankNicolsonResponse,
    EstimatorStatsSchema,
    ExperimentCompareRequest,
    ExperimentCompareResponse,
    ExperimentCreateRequest,
    ExperimentSchema,
    ExtractedIvPointSchema,
    HistogramBinSchema,
    LongstaffSchwartzRequest,
    LongstaffSchwartzResponse,
    LossHistogramBinSchema,
    LsmcConvergencePointSchema,
    McConvergencePointSchema,
    MonteCarloRequest,
    MonteCarloResponse,
    PdeConvergencePointSchema,
    PdeProfilePointSchema,
    PortfolioAnalyzeRequest,
    PortfolioAnalyzeResponse,
    PortfolioPositionSchema,
    PortfolioVarRequest,
    PortfolioVarResponse,
    PositionValuationSchema,
    ScenarioComparisonSchema,
    SpotCurvePointSchema,
    SurfaceArbitrageReportSchema,
    SurfaceBuildRequest,
    SurfaceBuildResponse,
    SurfaceEvaluateRequest,
    SurfaceEvaluateResponse,
    SviArbitrageCheckSchema,
    SviCalibrateRequest,
    SviFitResponse,
    SviParamsSchema,
    SviSmilePointSchema,
    TermStructurePointSchema,
    UnderlyingExposureSchema,
    VarMethodResultSchema,
    VolatilityCurvePointSchema,
)
from app.services.american.longstaff_schwartz import price_american_longstaff_schwartz
from app.services.data.datasets import (
    generate_synthetic_option_chain_dataset,
    parse_and_validate_option_chain_csv,
)
from app.services.data.repository import (
    get_dataset_by_id,
    get_experiment_by_id,
    list_experiments,
    record_calculation,
    save_dataset,
    save_experiment,
    to_dataset_metadata,
)
from app.services.monte_carlo.pricer import price_monte_carlo_european
from app.services.pde.crank_nicolson import price_pde_crank_nicolson
from app.services.portfolio.risk_engine import (
    PortfolioPositionInput,
    ScenarioShockInput,
    analyze_portfolio_risk,
)
from app.services.risk.var_es import calculate_portfolio_var_es
from app.services.surfaces.surface import (
    SurfaceBuildResult,
    SurfaceQuoteInput,
    build_implied_volatility_surface,
    evaluate_surface_point,
    generate_synthetic_surface_quotes,
)
from app.services.surfaces.svi import fit_raw_svi

phase2_router = APIRouter()


def _resolve_surface_inputs(
    payload: SurfaceBuildRequest, db: Session
) -> tuple[float, float, float, list[SurfaceQuoteInput], str, bool]:
    if payload.dataset_id is not None:
        rec = get_dataset_by_id(db, payload.dataset_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Dataset {payload.dataset_id} not found.")
        if rec.dataset_type != "option_chain":
            raise HTTPException(
                status_code=422,
                detail=f"Dataset {payload.dataset_id} is of type '{rec.dataset_type}', expected 'option_chain'.",
            )
        rows = json.loads(rec.observations_json)
        if payload.underlying:
            u_clean = payload.underlying.strip().upper()
            rows = [r for r in rows if str(r.get("underlying", "")).upper() == u_clean]
        if payload.observation_date:
            d_clean = payload.observation_date.strip()
            rows = [r for r in rows if str(r.get("observation_date", "")) == d_clean]
        if not rows:
            raise HTTPException(
                status_code=422,
                detail="No option contracts matched the selected underlying/observation_date filter.",
            )
        quotes = [
            SurfaceQuoteInput(
                strike=float(r["strike"]),
                maturity_years=float(r["maturity_years"]),
                market_price=float(r["selected_price"]),
                option_type=r["option_type"],
                rate=float(r["rate"]),
                dividend_yield=float(r["dividend_yield"]),
            )
            for r in rows
        ]
        spot_val = float(rows[0]["spot"])
        rate_val = float(rows[0]["rate"])
        div_val = float(rows[0]["dividend_yield"])
        return spot_val, rate_val, div_val, quotes, rec.data_mode, rec.is_synthetic

    if payload.use_synthetic_demo:
        quotes = generate_synthetic_surface_quotes(
            spot=payload.spot,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            skew_slope=payload.synthetic_skew_slope,
            curvature=payload.synthetic_curvature,
            base_atm_vol=payload.synthetic_base_atm_vol,
        )
        return (
            payload.spot,
            payload.rate,
            payload.dividend_yield,
            quotes,
            "synthetic_demo",
            True,
        )

    if not payload.quotes:
        raise HTTPException(
            status_code=422,
            detail="Provide either dataset_id, inline quotes, or set use_synthetic_demo=true.",
        )

    quotes = [
        SurfaceQuoteInput(
            strike=q.strike,
            maturity_years=q.maturity_years,
            market_price=q.market_price,
            option_type=q.option_type,
            rate=q.rate,
            dividend_yield=q.dividend_yield,
        )
        for q in payload.quotes
    ]
    return payload.spot, payload.rate, payload.dividend_yield, quotes, "user_imported", False


def _serialize_surface(res: SurfaceBuildResult) -> SurfaceBuildResponse:
    return SurfaceBuildResponse(
        spot=res.spot,
        rate=res.rate,
        dividend_yield=res.dividend_yield,
        data_mode=res.data_mode,
        is_synthetic=res.is_synthetic,
        extracted_points=[ExtractedIvPointSchema(**asdict(p)) for p in res.extracted_points],
        rejected_count=res.rejected_count,
        strikes_grid=res.strikes_grid,
        maturities_grid=res.maturities_grid,
        iv_grid=res.iv_grid,
        ssvi_iv_grid=res.ssvi_iv_grid,
        term_structure=[TermStructurePointSchema(**asdict(t)) for t in res.term_structure],
        svi_fits=[
            SviFitResponse(
                maturity_years=sf.maturity_years,
                forward_price=sf.forward_price,
                params=SviParamsSchema(**asdict(sf.params)),
                converged=sf.converged,
                iterations=sf.iterations,
                rmse_total_variance=sf.rmse_total_variance,
                rmse_iv=sf.rmse_iv,
                max_abs_iv_error=sf.max_abs_iv_error,
                points=[SviSmilePointSchema(**asdict(sp)) for sp in sf.points],
                arbitrage=SviArbitrageCheckSchema(**asdict(sf.arbitrage)),
                assumptions=sf.assumptions,
            )
            for sf in res.svi_fits
        ],
        ssvi_fit=serialize_ssvi_fit(res.ssvi_fit) if res.ssvi_fit else None,
        raw_svi_overall_rmse_iv=res.raw_svi_overall_rmse_iv,
        arbitrage_report=SurfaceArbitrageReportSchema(
            calendar_arbitrage_free=res.arbitrage_report.calendar_arbitrage_free,
            calendar_violations=[
                CalendarViolationSchema(**asdict(cv)) for cv in res.arbitrage_report.calendar_violations
            ],
            butterfly_violations_by_maturity=res.arbitrage_report.butterfly_violations_by_maturity,
            extrapolation_warnings=res.arbitrage_report.extrapolation_warnings,
            overall_warnings=res.arbitrage_report.overall_warnings,
        ),
        methodology_notes=res.methodology_notes,
    )


# --- B1: IV Surfaces & SVI ---
@phase2_router.post("/surfaces/build", response_model=SurfaceBuildResponse, tags=["IV Surfaces & SVI"])
def build_surface(payload: SurfaceBuildRequest, db: Session = Depends(get_db)) -> SurfaceBuildResponse:
    s, r, q, quotes, mode, is_synth = _resolve_surface_inputs(payload, db)
    try:
        res = build_implied_volatility_surface(
            spot=s,
            rate=r,
            dividend_yield=q,
            quotes=quotes,
            data_mode=mode,
            is_synthetic=is_synth,
            strike_grid_points=payload.strike_grid_points,
            fit_svi_slices=payload.fit_svi_slices,
            fit_joint_ssvi=payload.fit_joint_ssvi,
            enforce_ssvi_constraints=payload.enforce_ssvi_constraints,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="iv_surface",
        title=f"IV Surface ({len(res.maturities_grid)} expiries, {'Synthetic' if is_synth else 'User'})",
        summary=f"Extracted={len(res.extracted_points) - res.rejected_count}/{len(res.extracted_points)} | CalFree={res.arbitrage_report.calendar_arbitrage_free}",
        parameters={"spot": s, "maturities": len(res.maturities_grid), "is_synthetic": is_synth},
        result={"rejected_count": res.rejected_count, "svi_slices": len(res.svi_fits)},
    )
    return _serialize_surface(res)


@phase2_router.post("/surfaces/svi-fit", response_model=SviFitResponse, tags=["IV Surfaces & SVI"])
def calibrate_svi(payload: SviCalibrateRequest) -> SviFitResponse:
    try:
        sf = fit_raw_svi(
            strikes=payload.strikes,
            observed_ivs=payload.observed_ivs,
            spot=payload.spot,
            maturity_years=payload.maturity_years,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return SviFitResponse(
        maturity_years=sf.maturity_years,
        forward_price=sf.forward_price,
        params=SviParamsSchema(**asdict(sf.params)),
        converged=sf.converged,
        iterations=sf.iterations,
        rmse_total_variance=sf.rmse_total_variance,
        rmse_iv=sf.rmse_iv,
        max_abs_iv_error=sf.max_abs_iv_error,
        points=[SviSmilePointSchema(**asdict(sp)) for sp in sf.points],
        arbitrage=SviArbitrageCheckSchema(**asdict(sf.arbitrage)),
        assumptions=sf.assumptions,
    )


@phase2_router.post("/surfaces/evaluate", response_model=SurfaceEvaluateResponse, tags=["IV Surfaces & SVI"])
def evaluate_surface(payload: SurfaceEvaluateRequest, db: Session = Depends(get_db)) -> SurfaceEvaluateResponse:
    s, r, q, quotes, mode, is_synth = _resolve_surface_inputs(payload, db)
    try:
        surf = build_implied_volatility_surface(
            spot=s,
            rate=r,
            dividend_yield=q,
            quotes=quotes,
            data_mode=mode,
            is_synthetic=is_synth,
            strike_grid_points=payload.strike_grid_points,
            fit_svi_slices=False,
        )
        iv_est, extrap, warn = evaluate_surface_point(surf, payload.query_strike, payload.query_maturity)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return SurfaceEvaluateResponse(
        query_strike=payload.query_strike,
        query_maturity=payload.query_maturity,
        interpolated_iv=iv_est,
        extrapolated=extrap,
        warning=warn,
    )


@phase2_router.post("/surfaces/arbitrage", response_model=SurfaceArbitrageReportSchema, tags=["IV Surfaces & SVI"])
def diagnose_surface_arbitrage(
    payload: SurfaceBuildRequest, db: Session = Depends(get_db)
) -> SurfaceArbitrageReportSchema:
    s, r, q, quotes, mode, is_synth = _resolve_surface_inputs(payload, db)
    try:
        surf = build_implied_volatility_surface(
            spot=s,
            rate=r,
            dividend_yield=q,
            quotes=quotes,
            data_mode=mode,
            is_synthetic=is_synth,
            strike_grid_points=payload.strike_grid_points,
            fit_svi_slices=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    rep = surf.arbitrage_report
    return SurfaceArbitrageReportSchema(
        calendar_arbitrage_free=rep.calendar_arbitrage_free,
        calendar_violations=[CalendarViolationSchema(**asdict(cv)) for cv in rep.calendar_violations],
        butterfly_violations_by_maturity=rep.butterfly_violations_by_maturity,
        extrapolation_warnings=rep.extrapolation_warnings,
        overall_warnings=rep.overall_warnings,
    )


# --- B2: Monte Carlo ---
@phase2_router.post("/monte-carlo/price", response_model=MonteCarloResponse, tags=["Monte Carlo"])
def run_monte_carlo(payload: MonteCarloRequest, db: Session = Depends(get_db)) -> MonteCarloResponse:
    try:
        res = price_monte_carlo_european(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
            paths=payload.paths,
            steps=payload.steps,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="monte_carlo",
        title=f"MC {payload.option_type.upper()} (paths={payload.paths}, seed={payload.seed})",
        summary=f"Std={res.standard.price:.4f} | CV={res.control_variate.price:.4f} | BSM={res.bsm_benchmark:.4f}",
        parameters=payload.model_dump(),
        result={"standard": res.standard.price, "control_variate": res.control_variate.price},
    )
    return MonteCarloResponse(
        option_type=res.option_type,
        paths=res.paths,
        steps=res.steps,
        seed=res.seed,
        bsm_benchmark=res.bsm_benchmark,
        standard=EstimatorStatsSchema(**asdict(res.standard)),
        antithetic=EstimatorStatsSchema(**asdict(res.antithetic)),
        control_variate=EstimatorStatsSchema(**asdict(res.control_variate)),
        control_variate_beta=res.control_variate_beta,
        convergence_series=[McConvergencePointSchema(**asdict(c)) for c in res.convergence_series],
        terminal_spot_histogram=[HistogramBinSchema(**asdict(b)) for b in res.terminal_spot_histogram],
        notes=res.notes,
    )


# --- B3: Longstaff-Schwartz American Options ---
@phase2_router.post("/american/longstaff-schwartz", response_model=LongstaffSchwartzResponse, tags=["American Options"])
def run_longstaff_schwartz(
    payload: LongstaffSchwartzRequest, db: Session = Depends(get_db)
) -> LongstaffSchwartzResponse:
    try:
        res = price_american_longstaff_schwartz(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
            paths=payload.paths,
            steps=payload.steps,
            basis=payload.basis,
            degree=payload.degree,
            antithetic=payload.antithetic,
            seed=payload.seed,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="lsmc_american",
        title=f"LSMC American {payload.option_type.upper()} ({payload.basis} deg={payload.degree})",
        summary=f"LSMC={res.price:.4f} ± {res.standard_error:.4f} | CRR={res.crr_american_benchmark:.4f}",
        parameters=payload.model_dump(),
        result={"lsmc_price": res.price, "crr_american": res.crr_american_benchmark},
    )
    return LongstaffSchwartzResponse(
        option_type=res.option_type,
        price=res.price,
        standard_error=res.standard_error,
        ci_95_low=res.ci_95_low,
        ci_95_high=res.ci_95_high,
        paths=res.paths,
        steps=res.steps,
        basis=res.basis,
        degree=res.degree,
        antithetic=res.antithetic,
        seed=res.seed,
        early_exercise_path_fraction=res.early_exercise_path_fraction,
        exercised_at_t0=res.exercised_at_t0,
        crr_american_benchmark=res.crr_american_benchmark,
        bsm_european_benchmark=res.bsm_european_benchmark,
        early_exercise_premium_vs_bsm=res.early_exercise_premium_vs_bsm,
        diff_vs_crr_american=res.diff_vs_crr_american,
        convergence_series=[LsmcConvergencePointSchema(**asdict(c)) for c in res.convergence_series],
        notes=res.notes,
    )


# --- B4: Crank-Nicolson PDE ---
@phase2_router.post("/pde/crank-nicolson", response_model=CrankNicolsonResponse, tags=["PDE Pricing"])
def run_pde_crank_nicolson(payload: CrankNicolsonRequest, db: Session = Depends(get_db)) -> CrankNicolsonResponse:
    try:
        res = price_pde_crank_nicolson(
            spot=payload.spot,
            strike=payload.strike,
            time_to_maturity=payload.time_to_maturity,
            rate=payload.rate,
            dividend_yield=payload.dividend_yield,
            volatility=payload.volatility,
            option_type=payload.option_type,
            exercise_style=payload.exercise_style,
            spot_steps=payload.spot_steps,
            time_steps=payload.time_steps,
            s_max_multiplier=payload.s_max_multiplier,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="pde_pricing",
        title=f"CN-PDE {payload.exercise_style.title()} {payload.option_type.upper()} ({payload.spot_steps}x{payload.time_steps})",
        summary=f"PDE={res.price:.4f} | CRR={res.crr_benchmark:.4f}",
        parameters=payload.model_dump(),
        result={"pde_price": res.price, "crr_benchmark": res.crr_benchmark},
    )
    return CrankNicolsonResponse(
        option_type=res.option_type,
        exercise_style=res.exercise_style,
        price=res.price,
        spot_steps=res.spot_steps,
        time_steps=res.time_steps,
        s_max=res.s_max,
        ds=res.ds,
        dt=res.dt,
        bsm_european_benchmark=res.bsm_european_benchmark,
        crr_benchmark=res.crr_benchmark,
        error_vs_bsm=res.error_vs_bsm,
        error_vs_crr=res.error_vs_crr,
        grid_peclet_max=res.grid_peclet_max,
        rannacher_smoothing_used=res.rannacher_smoothing_used,
        convergence_series=[PdeConvergencePointSchema(**asdict(c)) for c in res.convergence_series],
        value_profile=[PdeProfilePointSchema(**asdict(p)) for p in res.value_profile],
        boundary_assumptions=res.boundary_assumptions,
        notes=res.notes,
    )


def _to_domain_positions(items: list[PortfolioPositionSchema]) -> list[PortfolioPositionInput]:
    return [
        PortfolioPositionInput(
            position_id=p.position_id,
            underlying=p.underlying,
            instrument_type=p.instrument_type,
            side=p.side,
            quantity=p.quantity,
            multiplier=p.multiplier,
            spot=p.spot,
            strike=p.strike,
            time_to_maturity=p.time_to_maturity,
            volatility=p.volatility,
            rate=p.rate,
            dividend_yield=p.dividend_yield,
            entry_price=p.entry_price,
        )
        for p in items
    ]


# --- B5: Portfolio Risk & Scenario Analysis ---
@phase2_router.post("/portfolio/analyze", response_model=PortfolioAnalyzeResponse, tags=["Portfolio Risk"])
def analyze_portfolio(payload: PortfolioAnalyzeRequest, db: Session = Depends(get_db)) -> PortfolioAnalyzeResponse:
    domain_positions = _to_domain_positions(payload.positions)
    shock = ScenarioShockInput(**payload.scenario_shock.model_dump()) if payload.scenario_shock else None
    try:
        res = analyze_portfolio_risk(domain_positions, scenario_shock=shock)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="portfolio_risk",
        title=f"Portfolio Risk ({len(payload.positions)} positions)",
        summary=f"Value={res.total_value:.2f} | DollarDelta={res.aggregated_dollar_delta:.2f} | Vega(1%)={res.aggregated_vega_per_1pct:.2f}",
        parameters={"positions_count": len(payload.positions)},
        result={"total_value": res.total_value, "dollar_delta": res.aggregated_dollar_delta},
    )
    return PortfolioAnalyzeResponse(
        total_value=res.total_value,
        total_unrealized_pnl=res.total_unrealized_pnl,
        has_multiple_underlyings=res.has_multiple_underlyings,
        has_mixed_maturities=res.has_mixed_maturities,
        aggregated_delta=res.aggregated_delta,
        aggregated_dollar_delta=res.aggregated_dollar_delta,
        aggregated_gamma=res.aggregated_gamma,
        aggregated_vega_per_1pct=res.aggregated_vega_per_1pct,
        aggregated_theta_daily=res.aggregated_theta_daily,
        aggregated_rho_per_1pct=res.aggregated_rho_per_1pct,
        positions=[PositionValuationSchema(**asdict(p)) for p in res.positions],
        by_underlying=[UnderlyingExposureSchema(**asdict(u)) for u in res.by_underlying],
        scenario=ScenarioComparisonSchema(**asdict(res.scenario)) if res.scenario else None,
        spot_curve=[SpotCurvePointSchema(**asdict(pt)) for pt in res.spot_curve],
        volatility_curve=[VolatilityCurvePointSchema(**asdict(pt)) for pt in res.volatility_curve],
        stress_matrix_spot_pcts=res.stress_matrix_spot_pcts,
        stress_matrix_vol_pts=res.stress_matrix_vol_pts,
        stress_matrix=res.stress_matrix,
        warnings=res.warnings,
        notes=res.notes,
    )


# --- B6: VaR & Expected Shortfall ---
@phase2_router.post("/risk/var-es", response_model=PortfolioVarResponse, tags=["VaR & Expected Shortfall"])
def compute_var_es(payload: PortfolioVarRequest, db: Session = Depends(get_db)) -> PortfolioVarResponse:
    domain_positions = _to_domain_positions(payload.positions)
    hist_returns = payload.historical_log_returns

    if payload.dataset_id is not None:
        rec = get_dataset_by_id(db, payload.dataset_id)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Dataset {payload.dataset_id} not found.")
        if rec.dataset_type != "historical_prices":
            raise HTTPException(
                status_code=422,
                detail="VaR historical dataset_id must reference a 'historical_prices' dataset.",
            )
        rows = json.loads(rec.observations_json)
        prices = np.array([float(r["price"]) for r in rows], dtype=np.float64)
        log_rets = np.log(prices[1:] / prices[:-1]).tolist()
        underlyings = sorted({p.underlying.strip().upper() for p in domain_positions})
        hist_returns = {underlyings[0]: log_rets} if len(underlyings) == 1 else {"DEFAULT": log_rets}

    try:
        res = calculate_portfolio_var_es(
            positions=domain_positions,
            confidence_level=payload.confidence_level,
            horizon_days=payload.horizon_days,
            simulations=payload.simulations,
            seed=payload.seed,
            historical_log_returns=hist_returns,
            annual_factor_vol_override=payload.annual_factor_vol_override,
            correlation_matrix=payload.correlation_matrix,
            annualization_factor=payload.annualization_factor,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    record_calculation(
        db=db,
        category="var_es",
        title=f"VaR/ES {payload.confidence_level:.1%} ({payload.horizon_days}d)",
        summary=f"MC VaR={res.monte_carlo.var:.2f} | MC ES={res.monte_carlo.expected_shortfall:.2f}",
        parameters={
            "confidence": payload.confidence_level,
            "horizon_days": payload.horizon_days,
            "simulations": payload.simulations,
        },
        result={"mc_var": res.monte_carlo.var, "mc_es": res.monte_carlo.expected_shortfall},
    )
    return PortfolioVarResponse(
        portfolio_value=res.portfolio_value,
        confidence_level=res.confidence_level,
        horizon_days=res.horizon_days,
        simulations=res.simulations,
        seed=res.seed,
        underlyings_count=res.underlyings_count,
        historical=VarMethodResultSchema(**asdict(res.historical)) if res.historical else None,
        parametric=VarMethodResultSchema(**asdict(res.parametric)),
        monte_carlo=VarMethodResultSchema(**asdict(res.monte_carlo)),
        loss_histogram=[LossHistogramBinSchema(**asdict(b)) for b in res.loss_histogram],
        backtest=BacktestDiagnosticsSchema(**asdict(res.backtest)) if res.backtest else None,
        methodology_notes=res.methodology_notes,
    )


# --- B7: Option-Chain Dataset Upload & Synthetic Demo ---
@phase2_router.post(
    "/datasets/option-chain/upload",
    response_model=DatasetMetadataSchema,
    tags=["Datasets & Volatility"],
)
async def upload_option_chain_csv(
    file: UploadFile = File(...),
    source_description: str = Form("User-uploaded option-chain CSV"),
    preferred_price_source: str = Form("mid"),
    default_rate: float = Form(0.04),
    default_dividend_yield: float = Form(0.0),
    db: Session = Depends(get_db),
) -> DatasetMetadataSchema:
    raw_bytes = await file.read()
    settings = get_settings()
    if len(raw_bytes) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Uploaded CSV exceeds maximum allowed size ({settings.max_upload_bytes // (1024 * 1024)} MB).",
        )
    filename = file.filename or "option_chain.csv"
    try:
        parsed = parse_and_validate_option_chain_csv(
            raw_bytes=raw_bytes,
            filename=filename,
            source_description=source_description,
            preferred_price_source=preferred_price_source,
            default_rate=default_rate,
            default_dividend_yield=default_dividend_yield,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    saved = save_dataset(db, parsed)
    return to_dataset_metadata(saved)


@phase2_router.post(
    "/datasets/option-chain/synthetic",
    response_model=DatasetMetadataSchema,
    tags=["Datasets & Volatility"],
)
def create_synthetic_option_chain(
    spot: float = 100.0,
    rate: float = 0.04,
    dividend_yield: float = 0.015,
    multi_asset: bool = False,
    db: Session = Depends(get_db),
) -> DatasetMetadataSchema:
    if spot <= 0:
        raise HTTPException(status_code=422, detail="spot must be strictly positive.")
    parsed = generate_synthetic_option_chain_dataset(
        spot=spot, rate=rate, dividend_yield=dividend_yield, multi_asset=multi_asset
    )
    saved = save_dataset(db, parsed)
    return to_dataset_metadata(saved)


# --- B8: Research Experiment Registry ---
def _serialize_experiment(rec: ExperimentRecord) -> ExperimentSchema:
    return ExperimentSchema(
        id=rec.id,
        name=rec.name,
        category=rec.category,
        model=rec.model,
        parameters=json.loads(rec.parameters_json),
        dataset_id=rec.dataset_id,
        dataset_checksum=rec.dataset_checksum,
        results=json.loads(rec.results_json),
        diagnostics=json.loads(rec.diagnostics_json),
        warnings=json.loads(rec.warnings_json),
        software_version=rec.software_version,
        seed=rec.seed,
        runtime_ms=rec.runtime_ms,
        created_at=rec.created_at.isoformat(),
    )


@phase2_router.post("/experiments", response_model=ExperimentSchema, tags=["Research Experiments"])
def create_experiment(payload: ExperimentCreateRequest, db: Session = Depends(get_db)) -> ExperimentSchema:
    try:
        rec = save_experiment(
            db=db,
            name=payload.name,
            category=payload.category,
            model=payload.model,
            parameters=payload.parameters,
            results=payload.results,
            diagnostics=payload.diagnostics,
            warnings=payload.warnings,
            dataset_id=payload.dataset_id,
            seed=payload.seed,
            runtime_ms=payload.runtime_ms,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return _serialize_experiment(rec)


@phase2_router.get("/experiments", response_model=list[ExperimentSchema], tags=["Research Experiments"])
def get_experiments(category: str | None = None, db: Session = Depends(get_db)) -> list[ExperimentSchema]:
    return [_serialize_experiment(rec) for rec in list_experiments(db, category=category)]


@phase2_router.get("/experiments/{experiment_id}", response_model=ExperimentSchema, tags=["Research Experiments"])
def get_experiment(experiment_id: int, db: Session = Depends(get_db)) -> ExperimentSchema:
    rec = get_experiment_by_id(db, experiment_id)
    if rec is None:
        raise HTTPException(status_code=404, detail=f"Experiment {experiment_id} not found.")
    return _serialize_experiment(rec)


@phase2_router.post(
    "/experiments/compare",
    response_model=ExperimentCompareResponse,
    tags=["Research Experiments"],
)
def compare_experiments(payload: ExperimentCompareRequest, db: Session = Depends(get_db)) -> ExperimentCompareResponse:
    items: list[ExperimentSchema] = []
    for eid in payload.experiment_ids:
        rec = get_experiment_by_id(db, eid)
        if rec is None:
            raise HTTPException(status_code=404, detail=f"Experiment {eid} not found.")
        items.append(_serialize_experiment(rec))

    param_keys = sorted({k for item in items for k in item.parameters})
    result_keys = sorted({k for item in items for k in item.results})
    return ExperimentCompareResponse(
        experiments=items,
        parameter_keys=param_keys,
        result_keys=result_keys,
    )
