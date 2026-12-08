from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.phase2 import SsviFitResponse


# --- Part 2: SSVI ---
class SsviObservationInputSchema(BaseModel):
    maturity_years: float = Field(..., gt=0, le=50)
    strike: float = Field(..., gt=0)
    observed_iv: float = Field(..., gt=0, le=10.0)


class SsviCalibrateRequest(BaseModel):
    observations: list[SsviObservationInputSchema] = Field(..., min_length=6, max_length=500)
    spot: float = Field(..., gt=0)
    rate: float = Field(0.04, ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0)
    enforce_sufficient_conditions: bool = True


# --- Part 3: Heston ---
class HestonParamsSchema(BaseModel):
    v0: float = Field(0.04, gt=1e-6, le=4.0)
    kappa: float = Field(2.0, gt=1e-4, le=30.0)
    theta: float = Field(0.05, gt=1e-6, le=4.0)
    xi: float = Field(0.35, gt=1e-4, le=5.0)
    rho: float = Field(-0.65, gt=-0.999, lt=0.999)


class HestonPriceRequest(BaseModel):
    spot: float = Field(100.0, gt=0)
    strike: float = Field(100.0, gt=0)
    time_to_maturity: float = Field(1.0, ge=0, le=50)
    rate: float = Field(0.04, ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.01, ge=-0.5, le=1.0)
    option_type: Literal["call", "put"] = "call"
    params: HestonParamsSchema = Field(default_factory=HestonParamsSchema)
    run_monte_carlo: bool = True
    mc_paths: int = Field(20_000, ge=100, le=100_000)
    mc_steps: int = Field(100, ge=5, le=400)
    seed: int = Field(42, ge=0, le=10_000_000)


class HestonCfResponse(BaseModel):
    option_type: Literal["call", "put"]
    price: float
    p1: float
    p2: float
    integration_error_p1: float
    integration_error_p2: float
    bsm_equiv_atm_vol_price: float
    feller_satisfied: bool
    feller_ratio: float
    runtime_ms: float
    notes: list[str]


class HestonMcConvergencePointSchema(BaseModel):
    paths: int
    mc_price: float
    standard_error: float


class HestonMcResponse(BaseModel):
    option_type: Literal["call", "put"]
    price: float
    standard_error: float
    ci_95_low: float
    ci_95_high: float
    cf_benchmark_price: float
    pricing_error_vs_cf: float
    paths: int
    steps: int
    seed: int
    negative_variance_fraction: float
    feller_satisfied: bool
    feller_ratio: float
    runtime_ms: float
    convergence_series: list[HestonMcConvergencePointSchema]
    notes: list[str]


class HestonPriceResponse(BaseModel):
    params: HestonParamsSchema
    characteristic_function: HestonCfResponse
    monte_carlo: HestonMcResponse | None


class HestonQuoteSchema(BaseModel):
    strike: float = Field(..., gt=0)
    maturity_years: float = Field(..., gt=0, le=50)
    market_price: float = Field(..., ge=0)
    option_type: Literal["call", "put"] = "call"


class HestonCalibrateRequest(BaseModel):
    dataset_id: int | None = None
    underlying: str | None = None
    observation_date: str | None = None
    use_synthetic_demo: bool = True
    spot: float = Field(100.0, gt=0)
    rate: float = Field(0.04, ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.01, ge=-0.5, le=1.0)
    quotes: list[HestonQuoteSchema] | None = None
    initial_guess: HestonParamsSchema | None = None


class HestonCalibratedPointSchema(BaseModel):
    strike: float
    maturity_years: float
    option_type: Literal["call", "put"]
    market_price: float
    model_price: float
    price_residual: float
    market_iv: float | None
    model_iv: float | None


class HestonCalibrateResponse(BaseModel):
    is_synthetic: bool
    params: HestonParamsSchema
    feller_satisfied: bool
    feller_ratio: float
    converged: bool
    optimizer_status: int
    optimizer_message: str
    iterations: int
    rmse_price: float
    rmse_iv: float | None
    max_abs_price_error: float
    runtime_ms: float
    points: list[HestonCalibratedPointSchema]
    notes: list[str]


# --- Part 4: Option-Chain Inspector ---
class OptionChainContractWithIvSchema(BaseModel):
    observation_date: str
    underlying: str
    spot: float
    strike: float
    expiry: str
    maturity_years: float
    option_type: str
    bid: float | None
    ask: float | None
    mid_price: float | None
    last_price: float | None
    selected_price: float
    price_source_used: str
    volume: float | None
    open_interest: float | None
    rate: float
    dividend_yield: float
    implied_volatility: float | None
    iv_converged: bool
    iv_error: str | None


class OptionChainInspectResponse(BaseModel):
    dataset_id: int
    name: str
    data_mode: str
    is_synthetic: bool
    sha256_checksum: str
    underlyings: list[str]
    observation_dates: list[str]
    underlying_counts: dict[str, int]
    total_contracts: int
    filtered_contracts: int
    valid_iv_count: int
    contracts: list[OptionChainContractWithIvSchema]


# --- Part 5: Rolling VaR & ES Backtesting ---
class RollingBacktestRequest(BaseModel):
    positions: list[dict] = Field(..., min_length=1, max_length=50)
    dataset_id: int | None = None
    log_returns: list[float] | None = None
    dates: list[str] | None = None
    confidence_level: float = Field(0.95, gt=0.5, lt=0.999)
    lookback_window: int = Field(60, ge=20, le=1000)
    method: Literal["historical", "parametric", "monte_carlo"] = "historical"
    mc_simulations: int = Field(2000, ge=200, le=50_000)
    seed: int = Field(42, ge=0, le=10_000_000)


class KupiecTestSchema(BaseModel):
    observations: int
    exceptions: int
    expected_exceptions: float
    observed_rate: float
    expected_rate: float
    lr_uc: float
    p_value: float
    reject_at_5pct: bool
    interpretation: str


class ChristoffersenTestSchema(BaseModel):
    n00: int
    n01: int
    n10: int
    n11: int
    pi0: float
    pi1: float
    pi_unconditional: float
    lr_ind: float
    p_value_ind: float
    reject_ind_at_5pct: bool
    lr_cc: float
    p_value_cc: float
    reject_cc_at_5pct: bool
    interpretation: str


class EsBacktestDiagnosticsSchema(BaseModel):
    exception_count: int
    mean_realized_exception_loss: float | None
    mean_predicted_es_on_exceptions: float | None
    realized_to_predicted_es_ratio: float | None
    acerbi_z2_statistic: float | None
    interpretation: str
    caveat: str


class RollingBacktestPointSchema(BaseModel):
    index: int
    date: str
    realized_return: float
    realized_loss: float
    predicted_var: float
    predicted_es: float
    is_exception: bool
    rolling_exception_rate: float


class RollingBacktestResponse(BaseModel):
    method: str
    confidence_level: float
    lookback_window: int
    total_returns: int
    tested_observations: int
    portfolio_value: float
    kupiec: KupiecTestSchema
    christoffersen: ChristoffersenTestSchema
    es_diagnostics: EsBacktestDiagnosticsSchema
    timeline: list[RollingBacktestPointSchema]
    methodology_notes: list[str]


# --- Part 6: Cross-Model Benchmark ---
class CrossModelBenchmarkRequest(BaseModel):
    spot: float = Field(100.0, gt=0)
    strike: float = Field(100.0, gt=0)
    time_to_maturity: float = Field(1.0, ge=0, le=50)
    rate: float = Field(0.05, ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.01, ge=-0.5, le=1.0)
    volatility: float = Field(0.25, gt=0.001, le=5.0)
    option_type: Literal["call", "put"] = "put"
    crr_steps: int = Field(300, ge=10, le=2000)
    mc_paths: int = Field(20_000, ge=500, le=100_000)
    mc_steps: int = Field(50, ge=5, le=300)
    pde_spot_steps: int = Field(160, ge=40, le=400)
    pde_time_steps: int = Field(160, ge=20, le=400)
    heston_kappa: float = Field(2.0, gt=0.01, le=20.0)
    heston_theta: float | None = Field(None, gt=1e-5, le=4.0)
    heston_xi: float = Field(0.35, gt=0.01, le=3.0)
    heston_rho: float = Field(-0.60, gt=-0.99, lt=0.99)
    seed: int = Field(42, ge=0, le=10_000_000)


class ModelBenchmarkRowSchema(BaseModel):
    model_id: str
    model_name: str
    regime: str
    exercise_style: str
    reference_model: str
    price: float
    abs_diff_vs_reference: float
    rel_diff_pct: float | None
    numerical_error_estimate: float | None
    runtime_ms: float
    convergence_status: str
    assumptions: str


class CrossModelBenchmarkResponse(BaseModel):
    option_type: Literal["call", "put"]
    bsm_european_price: float
    crr_american_price: float
    heston_cf_price: float
    rows: list[ModelBenchmarkRowSchema]
    compatibility_notes: list[str]


_ = SsviFitResponse
