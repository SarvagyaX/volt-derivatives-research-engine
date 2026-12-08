export type OptionType = 'call' | 'put';
export type ExerciseStyle = 'european' | 'american';

export interface OptionContractParams {
  spot: number;
  strike: number;
  time_to_maturity: number;
  rate: number;
  dividend_yield: number;
  volatility: number;
  option_type: OptionType;
}

export interface BlackScholesResponse {
  model: string;
  exercise_style: string;
  option_type: OptionType;
  price: number;
  d1: number | null;
  d2: number | null;
  nd1: number | null;
  nd2: number | null;
  discounted_spot: number;
  discounted_strike: number;
  intrinsic_value: number;
  time_value: number;
  boundary_case: string | null;
}

export interface BinomialResponse {
  model: string;
  option_type: OptionType;
  exercise_style: ExerciseStyle;
  price: number;
  steps: number;
  dt: number;
  u: number;
  d: number;
  risk_neutral_prob: number;
  early_exercise_nodes: number;
  early_exercise_optimal: boolean;
  intrinsic_value: number;
  time_value: number;
  tree_delta: number | null;
  boundary_case: string | null;
}

export interface ConvergencePoint {
  steps: number;
  european_binomial_price: number;
  american_binomial_price: number;
  european_error_vs_bsm: number;
  early_exercise_premium: number;
}

export interface ComparePricingResponse {
  black_scholes_european_price: number;
  binomial_european_price: number;
  binomial_american_price: number;
  european_model_difference: number;
  european_relative_difference_pct: number | null;
  american_early_exercise_premium: number;
  steps: number;
  convergence_series: ConvergencePoint[];
  assumptions: string[];
  notes: string[];
}

export interface NumericalGreeks {
  delta: number;
  gamma: number;
  vega_per_1pct: number;
  theta_daily: number;
  theta_annual: number;
  rho_per_1pct: number;
}

export interface GreekSensitivityPoint {
  x: number;
  price: number;
  delta: number;
  gamma: number;
  vega_per_1pct: number;
  theta_daily: number;
  rho_per_1pct: number;
}

export interface GreeksResponse {
  option_type: OptionType;
  theoretical_price: number;
  delta: number;
  gamma: number;
  vega_per_1pct: number;
  vega_per_unit: number;
  theta_daily: number;
  theta_annual: number;
  rho_per_1pct: number;
  rho_per_unit: number;
  boundary_case: string | null;
  conventions: Record<string, string>;
  numerical_check: NumericalGreeks | null;
  sweep_axis: string;
  sensitivity_curve: GreekSensitivityPoint[];
}

export interface PriceVolatilityPoint {
  volatility: number;
  theoretical_price: number;
}

export interface ImpliedVolatilityResponse {
  implied_volatility: number | null;
  converged: boolean;
  method_used: string;
  iterations: number;
  pricing_error: number | null;
  tolerance: number;
  lower_bound: number;
  upper_bound: number;
  failure_reason: string | null;
  price_vs_volatility_curve: PriceVolatilityPoint[];
}

export type InstrumentType = 'call' | 'put' | 'stock';
export type PositionSide = 'long' | 'short';

export interface StrategyLeg {
  instrument_type: InstrumentType;
  side: PositionSide;
  quantity: number;
  multiplier: number;
  strike: number | null;
  premium: number;
  entry_price: number | null;
}

export interface StrategyPreset {
  preset_id: string;
  strategy_name: string;
  legs: StrategyLeg[];
}

export interface PayoffPoint {
  spot: number;
  expiration_payoff: number;
  net_pnl: number;
}

export interface StrategyPayoffResponse {
  strategy_name: string;
  legs: StrategyLeg[];
  net_option_premium: number;
  premium_cashflow_label: string;
  breakeven_points: number[];
  max_profit: number | null;
  max_loss: number | null;
  is_max_profit_unbounded: boolean;
  is_max_loss_unbounded: boolean;
  curve: PayoffPoint[];
  notes: string[];
}

export interface DatasetMetadata {
  id: number;
  name: string;
  dataset_type?: string;
  data_frequency?: string;
  source_description: string;
  data_mode: string;
  is_synthetic: boolean;
  row_count: number;
  start_date: string;
  end_date: string;
  sha256_checksum: string;
  warnings: string[];
  uploaded_at: string;
}

export interface RollingWindowSummary {
  window: number;
  latest_annualized_vol: number | null;
  mean_annualized_vol: number | null;
  min_annualized_vol: number | null;
  max_annualized_vol: number | null;
  valid_points: number;
}

export interface VolatilitySeriesPoint {
  date: string;
  price: number;
  log_return: number | null;
  rolling_vols: Record<string, number | null>;
}

export interface HistoricalVolatilityResponse {
  dataset: DatasetMetadata | null;
  observations_count: number;
  returns_count: number;
  annualization_factor: number;
  estimator: string;
  ddof: number;
  full_sample_daily_vol: number;
  full_sample_annualized_vol: number;
  mean_daily_log_return: number;
  windows: number[];
  window_summaries: RollingWindowSummary[];
  series: VolatilitySeriesPoint[];
  methodology_notes: string[];
}

export interface RecentCalculation {
  id: number;
  category: string;
  title: string;
  summary: string;
  created_at: string;
}

export interface SampleScenario {
  id: string;
  label: string;
  description: string;
  is_synthetic: boolean;
  spot: number;
  strike: number;
  time_to_maturity: number;
  rate: number;
  dividend_yield: number;
  volatility: number;
  option_type: OptionType;
}

export interface OverviewSummaryResponse {
  engine_status: string;
  version: string;
  supported_models: string[];
  datasets_count: number;
  recent_calculations: RecentCalculation[];
  sample_scenarios: SampleScenario[];
}
