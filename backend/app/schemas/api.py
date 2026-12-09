import math
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


def _check_finite(v: float) -> float:
    if not math.isfinite(v):
        raise ValueError("Value must be finite (NaN/Inf are not allowed).")
    return v


class OptionContractInput(BaseModel):
    """Common option contract parameters."""

    spot: float = Field(..., gt=0, description="Underlying spot price S > 0.")
    strike: float = Field(..., gt=0, description="Option strike price K > 0.")
    time_to_maturity: float = Field(..., ge=0, le=50, description="Time to maturity T in years (>= 0).")
    rate: float = Field(..., ge=-0.5, le=1.0, description="Continuously compounded risk-free rate r.")
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0, description="Continuous dividend yield q.")
    volatility: float = Field(..., ge=0, le=10.0, description="Annualized volatility sigma (decimal, e.g. 0.25 = 25%).")
    option_type: Literal["call", "put"] = Field("call", description="Option right: call or put.")

    @field_validator("spot", "strike", "time_to_maturity", "rate", "dividend_yield", "volatility")
    @classmethod
    def ensure_finite(cls, v: float) -> float:
        return _check_finite(v)


class BlackScholesRequest(OptionContractInput):
    """Request payload for Black-Scholes-Merton European option pricing."""


class BlackScholesResponse(BaseModel):
    """Response payload for Black-Scholes-Merton pricing."""

    model: str = "Black-Scholes-Merton"
    exercise_style: str = "european"
    option_type: Literal["call", "put"]
    price: float
    d1: float | None
    d2: float | None
    nd1: float | None
    nd2: float | None
    discounted_spot: float
    discounted_strike: float
    intrinsic_value: float
    time_value: float
    boundary_case: str | None


class BinomialRequest(OptionContractInput):
    """Request payload for Cox-Ross-Rubinstein binomial tree pricing."""

    exercise_style: Literal["european", "american"] = Field(
        "european", description="Exercise style: european or american."
    )
    steps: int = Field(200, ge=1, le=5000, description="Number of binomial time steps (1..5000).")


class BinomialResponse(BaseModel):
    """Response payload for CRR binomial tree pricing."""

    model: str = "CRR Binomial Tree"
    option_type: Literal["call", "put"]
    exercise_style: Literal["european", "american"]
    price: float
    steps: int
    dt: float
    u: float
    d: float
    risk_neutral_prob: float
    early_exercise_nodes: int
    early_exercise_optimal: bool
    intrinsic_value: float
    time_value: float
    tree_delta: float | None
    boundary_case: str | None


class ComparePricingRequest(OptionContractInput):
    """Request payload for comparing BSM and CRR binomial models."""

    steps: int = Field(200, ge=1, le=5000, description="Primary binomial tree step count.")
    convergence_steps: list[int] | None = Field(None, description="Optional step counts for convergence curve.")


class ConvergencePointSchema(BaseModel):
    steps: int
    european_binomial_price: float
    american_binomial_price: float
    european_error_vs_bsm: float
    early_exercise_premium: float


class ComparePricingResponse(BaseModel):
    """Comparison across Black-Scholes-Merton and CRR Binomial models."""

    black_scholes_european_price: float
    binomial_european_price: float
    binomial_american_price: float
    european_model_difference: float
    european_relative_difference_pct: float | None
    american_early_exercise_premium: float
    steps: int
    convergence_series: list[ConvergencePointSchema]
    assumptions: list[str]
    notes: list[str]


class GreeksRequest(OptionContractInput):
    """Request payload for analytical Greeks and sensitivity curve."""

    include_numerical_check: bool = Field(True, description="Include finite-difference numerical Greeks verification.")
    sweep_axis: Literal["spot", "volatility", "time_to_maturity"] = Field(
        "spot", description="Axis for Greek sensitivity curve."
    )
    sweep_min: float | None = Field(None, gt=0, description="Optional lower bound for sweep.")
    sweep_max: float | None = Field(None, gt=0, description="Optional upper bound for sweep.")
    sweep_points: int = Field(41, ge=5, le=121, description="Number of points in sweep curve.")


class NumericalGreeksSchema(BaseModel):
    delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    theta_annual: float
    rho_per_1pct: float


class GreekSensitivityPointSchema(BaseModel):
    x: float
    price: float
    delta: float
    gamma: float
    vega_per_1pct: float
    theta_daily: float
    rho_per_1pct: float


class GreeksResponse(BaseModel):
    """Analytical Greeks, finite-difference verification, units, and sensitivity curve."""

    option_type: Literal["call", "put"]
    theoretical_price: float
    delta: float
    gamma: float
    vega_per_1pct: float
    vega_per_unit: float
    theta_daily: float
    theta_annual: float
    rho_per_1pct: float
    rho_per_unit: float
    boundary_case: str | None
    conventions: dict[str, str]
    numerical_check: NumericalGreeksSchema | None
    sweep_axis: str
    sensitivity_curve: list[GreekSensitivityPointSchema]


class ImpliedVolatilityRequest(BaseModel):
    """Request payload for BSM implied volatility solver."""

    market_price: float = Field(..., ge=0, description="Observed option market price.")
    spot: float = Field(..., gt=0)
    strike: float = Field(..., gt=0)
    time_to_maturity: float = Field(..., gt=0, le=50)
    rate: float = Field(..., ge=-0.5, le=1.0)
    dividend_yield: float = Field(0.0, ge=-0.5, le=1.0)
    option_type: Literal["call", "put"] = "call"
    tolerance: float = Field(1e-8, gt=0, le=1e-2)
    max_iterations: int = Field(100, ge=1, le=500)
    initial_guess: float = Field(0.25, gt=0, le=5.0)

    @field_validator(
        "market_price",
        "spot",
        "strike",
        "time_to_maturity",
        "rate",
        "dividend_yield",
        "tolerance",
        "initial_guess",
    )
    @classmethod
    def ensure_finite(cls, v: float) -> float:
        return _check_finite(v)


class PriceVolatilityPointSchema(BaseModel):
    volatility: float
    theoretical_price: float


class ImpliedVolatilityResponse(BaseModel):
    implied_volatility: float | None
    converged: bool
    method_used: str
    iterations: int
    pricing_error: float | None
    tolerance: float
    lower_bound: float
    upper_bound: float
    failure_reason: str | None
    price_vs_volatility_curve: list[PriceVolatilityPointSchema]


class StrategyLegSchema(BaseModel):
    instrument_type: Literal["call", "put", "stock"]
    side: Literal["long", "short"]
    quantity: float = Field(..., gt=0)
    multiplier: float = Field(100.0, gt=0)
    strike: float | None = Field(None, gt=0)
    premium: float = Field(0.0, ge=0)
    entry_price: float | None = Field(None, gt=0)

    @model_validator(mode="after")
    def validate_leg_fields(self) -> "StrategyLegSchema":
        if self.instrument_type in ("call", "put") and self.strike is None:
            raise ValueError("Option legs require a positive strike price.")
        if self.instrument_type == "stock" and self.entry_price is None:
            raise ValueError("Stock legs require a positive entry_price.")
        return self


class StrategyPayoffRequest(BaseModel):
    strategy_name: str = Field("Custom Strategy", min_length=1, max_length=120)
    legs: list[StrategyLegSchema] = Field(..., min_length=1, max_length=20)
    min_spot: float = Field(..., ge=0)
    max_spot: float = Field(..., gt=0)
    points: int = Field(121, ge=5, le=500)

    @model_validator(mode="after")
    def validate_range(self) -> "StrategyPayoffRequest":
        if self.max_spot <= self.min_spot:
            raise ValueError("max_spot must be strictly greater than min_spot.")
        return self


class PayoffPointSchema(BaseModel):
    spot: float
    expiration_payoff: float
    net_pnl: float


class StrategyPayoffResponse(BaseModel):
    strategy_name: str
    legs: list[StrategyLegSchema]
    net_option_premium: float
    premium_cashflow_label: str
    breakeven_points: list[float]
    max_profit: float | None
    max_loss: float | None
    is_max_profit_unbounded: bool
    is_max_loss_unbounded: bool
    curve: list[PayoffPointSchema]
    notes: list[str]


class StrategyPresetSchema(BaseModel):
    preset_id: str
    strategy_name: str
    legs: list[StrategyLegSchema]


class StrategyPresetsResponse(BaseModel):
    presets: list[StrategyPresetSchema]


class PriceObservationSchema(BaseModel):
    date: str
    price: float = Field(..., gt=0)


class HistoricalVolatilityRequest(BaseModel):
    dataset_id: int | None = Field(None, description="ID of an uploaded or synthetic dataset.")
    observations: list[PriceObservationSchema] | None = Field(
        None, description="Inline price observations if dataset_id is omitted."
    )
    windows: list[int] = Field(default_factory=lambda: [10, 21, 63])
    annualization_factor: int = Field(252, ge=1, le=366)
    use_sample_std: bool = Field(True, description="True uses sample std (ddof=1); False uses population std (ddof=0).")

    @model_validator(mode="after")
    def validate_source(self) -> "HistoricalVolatilityRequest":
        if self.dataset_id is None and not self.observations:
            raise ValueError("Either dataset_id or observations must be provided.")
        return self


class RollingWindowSummarySchema(BaseModel):
    window: int
    latest_annualized_vol: float | None
    mean_annualized_vol: float | None
    min_annualized_vol: float | None
    max_annualized_vol: float | None
    valid_points: int


class VolatilitySeriesPointSchema(BaseModel):
    date: str
    price: float
    log_return: float | None
    rolling_vols: dict[int, float | None]


class DatasetMetadataSchema(BaseModel):
    id: int
    name: str
    dataset_type: str = "historical_prices"
    data_frequency: str = "daily"
    source_description: str
    data_mode: str
    is_synthetic: bool
    row_count: int
    start_date: str
    end_date: str
    sha256_checksum: str
    warnings: list[str]
    uploaded_at: str


class DatasetDetailSchema(DatasetMetadataSchema):
    observations: list[PriceObservationSchema]


class HistoricalVolatilityResponse(BaseModel):
    dataset: DatasetMetadataSchema | None
    observations_count: int
    returns_count: int
    annualization_factor: int
    estimator: str
    ddof: int
    full_sample_daily_vol: float
    full_sample_annualized_vol: float
    mean_daily_log_return: float
    windows: list[int]
    window_summaries: list[RollingWindowSummarySchema]
    series: list[VolatilitySeriesPointSchema]
    methodology_notes: list[str]


class SyntheticDatasetRequest(BaseModel):
    regime: Literal["low_vol", "moderate_vol", "high_vol_shock"] = "moderate_vol"
    days: int = Field(252, ge=30, le=1500)
    initial_spot: float = Field(100.0, gt=0)
    seed: int = Field(42, ge=0, le=1_000_000)


class RecentCalculationSchema(BaseModel):
    id: int
    category: str
    title: str
    summary: str
    created_at: str


class SampleScenarioSchema(BaseModel):
    id: str
    label: str
    description: str
    is_synthetic: bool = True
    spot: float
    strike: float
    time_to_maturity: float
    rate: float
    dividend_yield: float
    volatility: float
    option_type: Literal["call", "put"]


class OverviewSummaryResponse(BaseModel):
    engine_status: str
    version: str
    supported_models: list[str]
    datasets_count: int
    recent_calculations: list[RecentCalculationSchema]
    sample_scenarios: list[SampleScenarioSchema]


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str


class ReadyResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    database_dialect: str
