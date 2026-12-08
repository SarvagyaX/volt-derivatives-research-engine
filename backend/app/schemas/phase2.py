import math
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


def _check_finite(v: float) -> float:
    if not math.isfinite(v):
        raise ValueError("Value must be finite (NaN/Inf are not allowed).")
    return v


# --- B1: IV Surface & SVI ---
class SurfaceQuoteSchema(BaseModel):
    strike: float = Field(..., gt=0)
    maturity_years: float = Field(..., gt=0, le=50)
    market_price: float = Field(..., ge=0)
    option_type: Literal["call", "put"] = "call"
    rate: float | None = Field(None, ge=-0.5, le=1.0)
    dividend_yield: float | None = Field(None, ge=-0.5, le=1.0)


class SurfaceBuildRequest(BaseModel):
    dataset_id: int | None = None
    underlying: str | None = None
    observation_date: str | None = None
    use_synthetic_demo: bool = False
    spot: float = Field(100.0, gt=0)
    rate: float = Field(0.04, ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.015, ge=-0.5, le=1.0)
    quotes: list[SurfaceQuoteSchema] | None = None
    strike_grid_points: int = Field(25, ge=5, le=80)
    fit_svi_slices: bool = True
    fit_joint_ssvi: bool = True
    enforce_ssvi_constraints: bool = True
    # Optional synthetic demo skew parameters
    synthetic_skew_slope: float = Field(-0.18, ge=-0.8, le=0.8)
    synthetic_curvature: float = Field(0.22, ge=0.0, le=2.0)
    synthetic_base_atm_vol: float = Field(0.22, gt=0.01, le=2.0)


class ExtractedIvPointSchema(BaseModel):
    strike: float
    maturity_years: float
    market_price: float
    option_type: Literal["call", "put"]
    implied_volatility: float | None
    converged: bool
    iterations: int
    pricing_error: float | None
    method_used: str
    failure_reason: str | None
    log_moneyness: float
    total_variance: float | None


class TermStructurePointSchema(BaseModel):
    maturity_years: float
    atm_iv: float
    skew_90_110: float | None
    min_iv: float
    max_iv: float
    valid_quotes: int


class SviParamsSchema(BaseModel):
    a: float
    b: float
    rho: float
    m: float
    sigma: float


class SviSmilePointSchema(BaseModel):
    strike: float
    log_moneyness: float
    observed_iv: float
    fitted_iv: float
    observed_total_variance: float
    fitted_total_variance: float
    iv_residual: float


class SviArbitrageCheckSchema(BaseModel):
    non_negative_variance: bool
    min_total_variance: float
    butterfly_arbitrage_free: bool
    min_g_value: float
    min_g_log_moneyness: float
    valid_parameter_constraints: bool
    warnings: list[str]


class SviFitResponse(BaseModel):
    maturity_years: float
    forward_price: float
    params: SviParamsSchema
    converged: bool
    iterations: int
    rmse_total_variance: float
    rmse_iv: float
    max_abs_iv_error: float
    points: list[SviSmilePointSchema]
    arbitrage: SviArbitrageCheckSchema
    assumptions: list[str]


class CalendarViolationSchema(BaseModel):
    t_short: float
    t_long: float
    log_moneyness: float
    variance_short: float
    variance_long: float


class SurfaceArbitrageReportSchema(BaseModel):
    calendar_arbitrage_free: bool
    calendar_violations: list[CalendarViolationSchema]
    butterfly_violations_by_maturity: dict[float, str]
    extrapolation_warnings: list[str]
    overall_warnings: list[str]


class SsviParamsSchema(BaseModel):
    rho: float
    eta: float
    gamma: float
    atm_total_variances: dict[float, float]


class SsviPointResidualSchema(BaseModel):
    maturity_years: float
    strike: float
    log_moneyness: float
    observed_iv: float
    fitted_iv: float
    observed_total_variance: float
    fitted_total_variance: float
    iv_residual: float


class SsviSliceDiagnosticsSchema(BaseModel):
    maturity_years: float
    atm_total_variance: float
    atm_iv: float
    phi_theta: float
    sufficient_butterfly_lhs1: float
    sufficient_butterfly_lhs2: float
    sufficient_butterfly_satisfied: bool
    numerical_butterfly_free: bool
    min_g_value: float
    min_g_log_moneyness: float
    rmse_iv: float


class SsviArbitrageReportSchema(BaseModel):
    constraints_enforced_in_calibration: list[str]
    post_calibration_checks_performed: list[str]
    sufficient_conditions_satisfied: bool
    sufficient_condition_note: str
    theta_monotone_non_decreasing: bool
    numerical_calendar_arbitrage_free: bool
    numerical_butterfly_arbitrage_free: bool
    min_calendar_diff: float
    min_g_value: float
    unresolved_violations: list[str]


class SsviFitResponse(BaseModel):
    params: SsviParamsSchema
    constrained_mode: bool
    converged: bool
    optimizer_status: int
    optimizer_message: str
    iterations: int
    rmse_total_variance: float
    rmse_iv: float
    max_abs_iv_error: float
    points: list[SsviPointResidualSchema]
    slice_diagnostics: list[SsviSliceDiagnosticsSchema]
    arbitrage_report: SsviArbitrageReportSchema
    assumptions: list[str]


class SurfaceBuildResponse(BaseModel):
    spot: float
    rate: float
    dividend_yield: float
    data_mode: str
    is_synthetic: bool
    extracted_points: list[ExtractedIvPointSchema]
    rejected_count: int
    strikes_grid: list[float]
    maturities_grid: list[float]
    iv_grid: list[list[float]]
    ssvi_iv_grid: list[list[float]] | None = None
    term_structure: list[TermStructurePointSchema]
    svi_fits: list[SviFitResponse]
    ssvi_fit: SsviFitResponse | None = None
    raw_svi_overall_rmse_iv: float | None = None
    arbitrage_report: SurfaceArbitrageReportSchema
    methodology_notes: list[str]


class SviCalibrateRequest(BaseModel):
    strikes: list[float] = Field(..., min_length=5, max_length=100)
    observed_ivs: list[float] = Field(..., min_length=5, max_length=100)
    spot: float = Field(..., gt=0)
    maturity_years: float = Field(..., gt=0, le=50)
    rate: float = Field(0.04, ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0)


class SurfaceEvaluateRequest(SurfaceBuildRequest):
    query_strike: float = Field(..., gt=0)
    query_maturity: float = Field(..., gt=0, le=50)


class SurfaceEvaluateResponse(BaseModel):
    query_strike: float
    query_maturity: float
    interpolated_iv: float
    extrapolated: bool
    warning: str | None


# --- B2: Monte Carlo ---
class MonteCarloRequest(BaseModel):
    spot: float = Field(..., gt=0)
    strike: float = Field(..., gt=0)
    time_to_maturity: float = Field(..., ge=0, le=50)
    rate: float = Field(..., ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0)
    volatility: float = Field(..., ge=0, le=5.0)
    option_type: Literal["call", "put"] = "call"
    paths: int = Field(20_000, ge=100, le=200_000)
    steps: int = Field(50, ge=1, le=500)
    seed: int = Field(42, ge=0, le=10_000_000)


class EstimatorStatsSchema(BaseModel):
    method: str
    price: float
    standard_error: float
    ci_95_low: float
    ci_95_high: float
    pricing_error_vs_bsm: float
    variance_reduction_ratio: float
    variance_reduction_improved: bool


class McConvergencePointSchema(BaseModel):
    paths: int
    standard_price: float
    antithetic_price: float
    control_variate_price: float
    standard_se: float
    antithetic_se: float
    control_variate_se: float


class HistogramBinSchema(BaseModel):
    bin_center: float
    count: int


class MonteCarloResponse(BaseModel):
    option_type: Literal["call", "put"]
    paths: int
    steps: int
    seed: int
    bsm_benchmark: float
    standard: EstimatorStatsSchema
    antithetic: EstimatorStatsSchema
    control_variate: EstimatorStatsSchema
    control_variate_beta: float
    convergence_series: list[McConvergencePointSchema]
    terminal_spot_histogram: list[HistogramBinSchema]
    notes: list[str]


# --- B3: Longstaff-Schwartz ---
class LongstaffSchwartzRequest(BaseModel):
    spot: float = Field(..., gt=0)
    strike: float = Field(..., gt=0)
    time_to_maturity: float = Field(..., ge=0, le=50)
    rate: float = Field(..., ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0)
    volatility: float = Field(..., ge=0, le=5.0)
    option_type: Literal["call", "put"] = "put"
    paths: int = Field(20_000, ge=200, le=100_000)
    steps: int = Field(50, ge=5, le=250)
    basis: Literal["laguerre", "polynomial"] = "laguerre"
    degree: int = Field(3, ge=2, le=4)
    antithetic: bool = True
    seed: int = Field(42, ge=0, le=10_000_000)


class LsmcConvergencePointSchema(BaseModel):
    paths: int
    lsmc_price: float
    standard_error: float


class LongstaffSchwartzResponse(BaseModel):
    option_type: Literal["call", "put"]
    price: float
    standard_error: float
    ci_95_low: float
    ci_95_high: float
    paths: int
    steps: int
    basis: str
    degree: int
    antithetic: bool
    seed: int
    early_exercise_path_fraction: float
    exercised_at_t0: bool
    crr_american_benchmark: float
    bsm_european_benchmark: float
    early_exercise_premium_vs_bsm: float
    diff_vs_crr_american: float
    convergence_series: list[LsmcConvergencePointSchema]
    notes: list[str]


# --- B4: Crank-Nicolson PDE ---
class CrankNicolsonRequest(BaseModel):
    spot: float = Field(..., gt=0)
    strike: float = Field(..., gt=0)
    time_to_maturity: float = Field(..., ge=0, le=50)
    rate: float = Field(..., ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0)
    volatility: float = Field(..., ge=0, le=5.0)
    option_type: Literal["call", "put"] = "call"
    exercise_style: Literal["european", "american"] = "european"
    spot_steps: int = Field(160, ge=20, le=600)
    time_steps: int = Field(160, ge=10, le=1000)
    s_max_multiplier: float = Field(3.5, ge=2.0, le=8.0)


class PdeConvergencePointSchema(BaseModel):
    spot_steps: int
    time_steps: int
    pde_price: float
    error_vs_bsm: float | None
    error_vs_crr: float


class PdeProfilePointSchema(BaseModel):
    spot: float
    option_value: float
    intrinsic_value: float


class CrankNicolsonResponse(BaseModel):
    option_type: Literal["call", "put"]
    exercise_style: Literal["european", "american"]
    price: float
    spot_steps: int
    time_steps: int
    s_max: float
    ds: float
    dt: float
    bsm_european_benchmark: float
    crr_benchmark: float
    error_vs_bsm: float | None
    error_vs_crr: float
    grid_peclet_max: float
    rannacher_smoothing_used: bool
    convergence_series: list[PdeConvergencePointSchema]
    value_profile: list[PdeProfilePointSchema]
    boundary_assumptions: list[str]
    notes: list[str]


# --- B5 & B6: Portfolio Risk, Scenarios, VaR & ES ---
class PortfolioPositionSchema(BaseModel):
    position_id: str = Field(..., min_length=1, max_length=64)
    underlying: str = Field("EQ_A", min_length=1, max_length=32)
    instrument_type: Literal["call", "put", "stock"]
    side: Literal["long", "short"]
    quantity: float = Field(..., gt=0)
    multiplier: float = Field(100.0, gt=0)
    spot: float = Field(..., gt=0)
    strike: float | None = Field(None, gt=0)
    time_to_maturity: float = Field(0.5, ge=0, le=50)
    volatility: float = Field(0.25, ge=0, le=5.0)
    rate: float = Field(0.05, ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0)
    entry_price: float | None = Field(None, ge=0)

    @model_validator(mode="after")
    def validate_opt(self) -> "PortfolioPositionSchema":
        if self.instrument_type in ("call", "put") and self.strike is None:
            raise ValueError("Option positions require a positive strike.")
        return self


class ScenarioShockSchema(BaseModel):
    spot_shock_pct: float = Field(0.0, gt=-0.99, le=5.0)
    vol_shock_pts: float = Field(0.0, ge=-2.0, le=5.0)
    rate_shock_pts: float = Field(0.0, ge=-0.5, le=0.5)
    div_shock_pts: float = Field(0.0, ge=-0.5, le=0.5)
    days_decay: float = Field(0.0, ge=0.0, le=3650.0)


class PortfolioAnalyzeRequest(BaseModel):
    positions: list[PortfolioPositionSchema] = Field(..., min_length=1, max_length=100)
    scenario_shock: ScenarioShockSchema | None = None


class PositionValuationSchema(BaseModel):
    position_id: str
    underlying: str
    instrument_type: str
    side: str
    quantity: float
    multiplier: float
    unit_price: float
    market_value: float
    unrealized_pnl: float | None
    delta: float
    dollar_delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    rho_per_1pct: float
    value_share_abs_pct: float


class UnderlyingExposureSchema(BaseModel):
    underlying: str
    spot: float
    position_count: int
    market_value: float
    delta: float
    dollar_delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    rho_per_1pct: float


class ScenarioComparisonSchema(BaseModel):
    base_value: float
    shocked_value: float
    scenario_pnl: float
    taylor_estimate_pnl: float
    base_delta: float
    shocked_delta: float
    base_gamma: float
    shocked_gamma: float
    base_vega_per_1pct: float
    shocked_vega_per_1pct: float
    base_theta_daily: float
    shocked_theta_daily: float
    base_rho_per_1pct: float
    shocked_rho_per_1pct: float


class SpotCurvePointSchema(BaseModel):
    spot_shock_pct: float
    reference_spot: float
    theoretical_value: float
    scenario_pnl: float
    expiration_payoff_pnl: float


class VolatilityCurvePointSchema(BaseModel):
    vol_shift_pts: float
    portfolio_value: float
    pnl_vs_base: float


class PortfolioAnalyzeResponse(BaseModel):
    total_value: float
    total_unrealized_pnl: float | None
    has_multiple_underlyings: bool
    has_mixed_maturities: bool
    aggregated_delta: float | None
    aggregated_dollar_delta: float
    aggregated_gamma: float | None
    aggregated_vega_per_1pct: float
    aggregated_theta_daily: float
    aggregated_rho_per_1pct: float
    positions: list[PositionValuationSchema]
    by_underlying: list[UnderlyingExposureSchema]
    scenario: ScenarioComparisonSchema | None
    spot_curve: list[SpotCurvePointSchema]
    volatility_curve: list[VolatilityCurvePointSchema]
    stress_matrix_spot_pcts: list[float]
    stress_matrix_vol_pts: list[float]
    stress_matrix: list[list[float]]
    warnings: list[str]
    notes: list[str]


class PortfolioVarRequest(BaseModel):
    positions: list[PortfolioPositionSchema] = Field(..., min_length=1, max_length=100)
    confidence_level: float = Field(0.95, gt=0.5, lt=0.9995)
    horizon_days: int = Field(1, ge=1, le=252)
    simulations: int = Field(10_000, ge=500, le=100_000)
    seed: int = Field(42, ge=0, le=10_000_000)
    dataset_id: int | None = None
    historical_log_returns: dict[str, list[float]] | None = None
    annual_factor_vol_override: dict[str, float] | None = None
    correlation_matrix: list[list[float]] | None = None
    annualization_factor: int = Field(252, ge=1, le=366)


class VarMethodResultSchema(BaseModel):
    method: str
    var: float
    expected_shortfall: float
    mean_pnl: float
    std_pnl: float
    var_pct_of_abs_value: float | None
    notes: list[str]


class LossHistogramBinSchema(BaseModel):
    loss_center: float
    count: int


class BacktestDiagnosticsSchema(BaseModel):
    observations_tested: int
    exceedance_count: int
    exceedance_rate: float
    expected_rate: float
    coverage_status: str
    caveat: str


class PortfolioVarResponse(BaseModel):
    portfolio_value: float
    confidence_level: float
    horizon_days: int
    simulations: int
    seed: int
    underlyings_count: int
    historical: VarMethodResultSchema | None
    parametric: VarMethodResultSchema
    monte_carlo: VarMethodResultSchema
    loss_histogram: list[LossHistogramBinSchema]
    backtest: BacktestDiagnosticsSchema | None
    methodology_notes: list[str]


# --- B8: Research Experiments ---
class ExperimentCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    category: str = Field(..., min_length=1, max_length=60)
    model: str = Field(..., min_length=1, max_length=80)
    parameters: dict[str, Any]
    results: dict[str, Any]
    diagnostics: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    dataset_id: int | None = None
    seed: int | None = None
    runtime_ms: float | None = None


class ExperimentSchema(BaseModel):
    id: int
    name: str
    category: str
    model: str
    parameters: dict[str, Any]
    dataset_id: int | None
    dataset_checksum: str | None
    results: dict[str, Any]
    diagnostics: dict[str, Any]
    warnings: list[str]
    software_version: str
    seed: int | None
    runtime_ms: float | None = None
    created_at: str


class ExperimentCompareRequest(BaseModel):
    experiment_ids: list[int] = Field(..., min_length=2, max_length=6)


class ExperimentCompareResponse(BaseModel):
    experiments: list[ExperimentSchema]
    parameter_keys: list[str]
    result_keys: list[str]
