import type { OptionType, ExerciseStyle } from '@/types/api';

export interface SurfaceQuoteInput {
  strike: number;
  maturity_years: number;
  market_price: number;
  option_type: OptionType;
  rate?: number;
  dividend_yield?: number;
}

export interface ExtractedIvPoint {
  strike: number;
  maturity_years: number;
  market_price: number;
  option_type: OptionType;
  implied_volatility: number | null;
  converged: boolean;
  iterations: number;
  pricing_error: number | null;
  method_used: string;
  failure_reason: string | null;
  log_moneyness: number;
  total_variance: number | null;
}

export interface TermStructurePoint {
  maturity_years: number;
  atm_iv: number;
  skew_90_110: number | null;
  min_iv: number;
  max_iv: number;
  valid_quotes: number;
}

export interface SviParams {
  a: number;
  b: number;
  rho: number;
  m: number;
  sigma: number;
}

export interface SviSmilePoint {
  strike: number;
  log_moneyness: number;
  observed_iv: number;
  fitted_iv: number;
  observed_total_variance: number;
  fitted_total_variance: number;
  iv_residual: number;
}

export interface SviArbitrageCheck {
  non_negative_variance: boolean;
  min_total_variance: number;
  butterfly_arbitrage_free: boolean;
  min_g_value: number;
  min_g_log_moneyness: number;
  valid_parameter_constraints: boolean;
  warnings: string[];
}

export interface SviFitResponse {
  maturity_years: number;
  forward_price: number;
  params: SviParams;
  converged: boolean;
  iterations: number;
  rmse_total_variance: number;
  rmse_iv: number;
  max_abs_iv_error: number;
  points: SviSmilePoint[];
  arbitrage: SviArbitrageCheck;
  assumptions: string[];
}

export interface CalendarViolation {
  t_short: number;
  t_long: number;
  log_moneyness: number;
  variance_short: number;
  variance_long: number;
}

export interface SurfaceArbitrageReport {
  calendar_arbitrage_free: boolean;
  calendar_violations: CalendarViolation[];
  butterfly_violations_by_maturity: Record<string, string>;
  extrapolation_warnings: string[];
  overall_warnings: string[];
}

export interface SurfaceBuildResponse {
  spot: number;
  rate: number;
  dividend_yield: number;
  data_mode: string;
  is_synthetic: boolean;
  extracted_points: ExtractedIvPoint[];
  rejected_count: number;
  strikes_grid: number[];
  maturities_grid: number[];
  iv_grid: number[][];
  ssvi_iv_grid?: number[][] | null;
  term_structure: TermStructurePoint[];
  svi_fits: SviFitResponse[];
  ssvi_fit?: SsviFitResponse | null;
  raw_svi_overall_rmse_iv?: number | null;
  arbitrage_report: SurfaceArbitrageReport;
  methodology_notes: string[];
}

export interface SsviParams {
  rho: number;
  eta: number;
  gamma: number;
  atm_total_variances: Record<string, number>;
}

export interface SsviPointResidual {
  maturity_years: number;
  strike: number;
  log_moneyness: number;
  observed_iv: number;
  fitted_iv: number;
  observed_total_variance: number;
  fitted_total_variance: number;
  iv_residual: number;
}

export interface SsviSliceDiagnostics {
  maturity_years: number;
  atm_total_variance: number;
  atm_iv: number;
  phi_theta: number;
  sufficient_butterfly_lhs1: number;
  sufficient_butterfly_lhs2: number;
  sufficient_butterfly_satisfied: boolean;
  numerical_butterfly_free: boolean;
  min_g_value: number;
  min_g_log_moneyness: number;
  rmse_iv: number;
}

export interface SsviArbitrageReport {
  constraints_enforced_in_calibration: string[];
  post_calibration_checks_performed: string[];
  sufficient_conditions_satisfied: boolean;
  sufficient_condition_note: string;
  theta_monotone_non_decreasing: boolean;
  numerical_calendar_arbitrage_free: boolean;
  numerical_butterfly_arbitrage_free: boolean;
  min_calendar_diff: number;
  min_g_value: number;
  unresolved_violations: string[];
}

export interface SsviFitResponse {
  params: SsviParams;
  constrained_mode: boolean;
  converged: boolean;
  optimizer_status: number;
  optimizer_message: string;
  iterations: number;
  rmse_total_variance: number;
  rmse_iv: number;
  max_abs_iv_error: number;
  points: SsviPointResidual[];
  slice_diagnostics: SsviSliceDiagnostics[];
  arbitrage_report: SsviArbitrageReport;
  assumptions: string[];
}

export interface SurfaceEvaluateResponse {
  query_strike: number;
  query_maturity: number;
  interpolated_iv: number;
  extrapolated: boolean;
  warning: string | null;
}

export interface EstimatorStats {
  method: string;
  price: number;
  standard_error: number;
  ci_95_low: number;
  ci_95_high: number;
  pricing_error_vs_bsm: number;
  variance_reduction_ratio: number;
  variance_reduction_improved: boolean;
}

export interface McConvergencePoint {
  paths: number;
  standard_price: number;
  antithetic_price: number;
  control_variate_price: number;
  standard_se: number;
  antithetic_se: number;
  control_variate_se: number;
}

export interface HistogramBin {
  bin_center: number;
  count: number;
}

export interface MonteCarloResponse {
  option_type: OptionType;
  paths: number;
  steps: number;
  seed: number;
  bsm_benchmark: number;
  standard: EstimatorStats;
  antithetic: EstimatorStats;
  control_variate: EstimatorStats;
  control_variate_beta: number;
  convergence_series: McConvergencePoint[];
  terminal_spot_histogram: HistogramBin[];
  notes: string[];
}

export interface LsmcConvergencePoint {
  paths: number;
  lsmc_price: number;
  standard_error: number;
}

export interface LongstaffSchwartzResponse {
  option_type: OptionType;
  price: number;
  standard_error: number;
  ci_95_low: number;
  ci_95_high: number;
  paths: number;
  steps: number;
  basis: string;
  degree: number;
  antithetic: boolean;
  seed: number;
  early_exercise_path_fraction: number;
  exercised_at_t0: boolean;
  crr_american_benchmark: number;
  bsm_european_benchmark: number;
  early_exercise_premium_vs_bsm: number;
  diff_vs_crr_american: number;
  convergence_series: LsmcConvergencePoint[];
  notes: string[];
}

export interface PdeConvergencePoint {
  spot_steps: number;
  time_steps: number;
  pde_price: number;
  error_vs_bsm: number | null;
  error_vs_crr: number;
}

export interface PdeProfilePoint {
  spot: number;
  option_value: number;
  intrinsic_value: number;
}

export interface CrankNicolsonResponse {
  option_type: OptionType;
  exercise_style: ExerciseStyle;
  price: number;
  spot_steps: number;
  time_steps: number;
  s_max: number;
  ds: number;
  dt: number;
  bsm_european_benchmark: number;
  crr_benchmark: number;
  error_vs_bsm: number | null;
  error_vs_crr: number;
  grid_peclet_max: number;
  rannacher_smoothing_used: boolean;
  convergence_series: PdeConvergencePoint[];
  value_profile: PdeProfilePoint[];
  boundary_assumptions: string[];
  notes: string[];
}

export interface PortfolioPosition {
  position_id: string;
  underlying: string;
  instrument_type: 'call' | 'put' | 'stock';
  side: 'long' | 'short';
  quantity: number;
  multiplier: number;
  spot: number;
  strike: number | null;
  time_to_maturity: number;
  volatility: number;
  rate: number;
  dividend_yield: number;
  entry_price: number | null;
}

export interface ScenarioShock {
  spot_shock_pct: number;
  vol_shock_pts: number;
  rate_shock_pts: number;
  div_shock_pts: number;
  days_decay: number;
}

export interface PositionValuation {
  position_id: string;
  underlying: string;
  instrument_type: string;
  side: string;
  quantity: number;
  multiplier: number;
  unit_price: number;
  market_value: number;
  unrealized_pnl: number | null;
  delta: number;
  dollar_delta: number;
  gamma: number;
  vega_per_1pct: number;
  theta_daily: number;
  rho_per_1pct: number;
  value_share_abs_pct: number;
}

export interface UnderlyingExposure {
  underlying: string;
  spot: number;
  position_count: number;
  market_value: number;
  delta: number;
  dollar_delta: number;
  gamma: number;
  vega_per_1pct: number;
  theta_daily: number;
  rho_per_1pct: number;
}

export interface ScenarioComparison {
  base_value: number;
  shocked_value: number;
  scenario_pnl: number;
  taylor_estimate_pnl: number;
  base_delta: number;
  shocked_delta: number;
  base_gamma: number;
  shocked_gamma: number;
  base_vega_per_1pct: number;
  shocked_vega_per_1pct: number;
  base_theta_daily: number;
  shocked_theta_daily: number;
  base_rho_per_1pct: number;
  shocked_rho_per_1pct: number;
}

export interface SpotCurvePoint {
  spot_shock_pct: number;
  reference_spot: number;
  theoretical_value: number;
  scenario_pnl: number;
  expiration_payoff_pnl: number;
}

export interface VolatilityCurvePoint {
  vol_shift_pts: number;
  portfolio_value: number;
  pnl_vs_base: number;
}

export interface PortfolioAnalyzeResponse {
  total_value: number;
  total_unrealized_pnl: number | null;
  has_multiple_underlyings: boolean;
  has_mixed_maturities: boolean;
  aggregated_delta: number | null;
  aggregated_dollar_delta: number;
  aggregated_gamma: number | null;
  aggregated_vega_per_1pct: number;
  aggregated_theta_daily: number;
  aggregated_rho_per_1pct: number;
  positions: PositionValuation[];
  by_underlying: UnderlyingExposure[];
  scenario: ScenarioComparison | null;
  spot_curve: SpotCurvePoint[];
  volatility_curve: VolatilityCurvePoint[];
  stress_matrix_spot_pcts: number[];
  stress_matrix_vol_pts: number[];
  stress_matrix: number[][];
  warnings: string[];
  notes: string[];
}

export interface VarMethodResult {
  method: string;
  var: number;
  expected_shortfall: number;
  mean_pnl: number;
  std_pnl: number;
  var_pct_of_abs_value: number | null;
  notes: string[];
}

export interface LossHistogramBin {
  loss_center: number;
  count: number;
}

export interface BacktestDiagnostics {
  observations_tested: number;
  exceedance_count: number;
  exceedance_rate: number;
  expected_rate: number;
  coverage_status: string;
  caveat: string;
}

export interface PortfolioVarResponse {
  portfolio_value: number;
  confidence_level: number;
  horizon_days: intLike;
  simulations: number;
  seed: number;
  underlyings_count: number;
  historical: VarMethodResult | null;
  parametric: VarMethodResult;
  monte_carlo: VarMethodResult;
  loss_histogram: LossHistogramBin[];
  backtest: BacktestDiagnostics | null;
  methodology_notes: string[];
}

type intLike = number;

export interface ExperimentRecordDto {
  id: number;
  name: string;
  category: string;
  model: string;
  parameters: Record<string, unknown>;
  dataset_id: number | null;
  dataset_checksum: string | null;
  results: Record<string, unknown>;
  diagnostics: Record<string, unknown>;
  warnings: string[];
  software_version: string;
  seed: number | null;
  runtime_ms?: number | null;
  created_at: string;
}

export interface ExperimentCompareResponse {
  experiments: ExperimentRecordDto[];
  parameter_keys: string[];
  result_keys: string[];
}
