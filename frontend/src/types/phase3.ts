import type { OptionType } from '@/types/api';
import type { PortfolioPosition, SsviFitResponse } from '@/types/phase2';

export interface SsviObservationInput {
  maturity_years: number;
  strike: number;
  observed_iv: number;
}

export type SsviFitResultDto = SsviFitResponse;

export interface HestonParamsDto {
  v0: number;
  kappa: number;
  theta: number;
  xi: number;
  rho: number;
}

export interface HestonCfResponse {
  option_type: OptionType;
  price: number;
  p1: number;
  p2: number;
  integration_error_p1: number;
  integration_error_p2: number;
  bsm_equiv_atm_vol_price: number;
  feller_satisfied: boolean;
  feller_ratio: number;
  runtime_ms: number;
  notes: string[];
}

export interface HestonMcConvergencePoint {
  paths: number;
  mc_price: number;
  standard_error: number;
}

export interface HestonMcResponse {
  option_type: OptionType;
  price: number;
  standard_error: number;
  ci_95_low: number;
  ci_95_high: number;
  cf_benchmark_price: number;
  pricing_error_vs_cf: number;
  paths: number;
  steps: number;
  seed: number;
  negative_variance_fraction: number;
  feller_satisfied: boolean;
  feller_ratio: number;
  runtime_ms: number;
  convergence_series: HestonMcConvergencePoint[];
  notes: string[];
}

export interface HestonPriceResponse {
  params: HestonParamsDto;
  characteristic_function: HestonCfResponse;
  monte_carlo: HestonMcResponse | null;
}

export interface HestonCalibratedPoint {
  strike: number;
  maturity_years: number;
  option_type: OptionType;
  market_price: number;
  model_price: number;
  price_residual: number;
  market_iv: number | null;
  model_iv: number | null;
}

export interface HestonCalibrateResponse {
  is_synthetic: boolean;
  params: HestonParamsDto;
  feller_satisfied: boolean;
  feller_ratio: number;
  converged: boolean;
  optimizer_status: number;
  optimizer_message: string;
  iterations: number;
  rmse_price: number;
  rmse_iv: number | null;
  max_abs_price_error: number;
  runtime_ms: number;
  points: HestonCalibratedPoint[];
  notes: string[];
}

export interface OptionChainContractWithIv {
  observation_date: string;
  underlying: string;
  spot: number;
  strike: number;
  expiry: string;
  maturity_years: number;
  option_type: string;
  bid: number | null;
  ask: number | null;
  mid_price: number | null;
  last_price: number | null;
  selected_price: number;
  price_source_used: string;
  volume: number | null;
  open_interest: number | null;
  rate: number;
  dividend_yield: number;
  implied_volatility: number | null;
  iv_converged: boolean;
  iv_error: string | null;
}

export interface OptionChainInspectResponse {
  dataset_id: number;
  name: string;
  data_mode: string;
  is_synthetic: boolean;
  sha256_checksum: string;
  underlyings: string[];
  observation_dates: string[];
  underlying_counts: Record<string, number>;
  total_contracts: number;
  filtered_contracts: number;
  valid_iv_count: number;
  contracts: OptionChainContractWithIv[];
}

export type BacktestMethod = 'historical' | 'parametric' | 'monte_carlo';

export interface KupiecTestDto {
  observations: number;
  exceptions: number;
  expected_exceptions: number;
  observed_rate: number;
  expected_rate: number;
  lr_uc: number;
  p_value: number;
  reject_at_5pct: boolean;
  interpretation: string;
}

export interface ChristoffersenTestDto {
  n00: number;
  n01: number;
  n10: number;
  n11: number;
  pi0: number;
  pi1: number;
  pi_unconditional: number;
  lr_ind: number;
  p_value_ind: number;
  reject_ind_at_5pct: boolean;
  lr_cc: number;
  p_value_cc: number;
  reject_cc_at_5pct: boolean;
  interpretation: string;
}

export interface EsBacktestDiagnosticsDto {
  exception_count: number;
  mean_realized_exception_loss: number | null;
  mean_predicted_es_on_exceptions: number | null;
  realized_to_predicted_es_ratio: number | null;
  acerbi_z2_statistic: number | null;
  interpretation: string;
  caveat: string;
}

export interface RollingBacktestPointDto {
  index: number;
  date: string;
  realized_return: number;
  realized_loss: number;
  predicted_var: number;
  predicted_es: number;
  is_exception: boolean;
  rolling_exception_rate: number;
}

export interface RollingBacktestResponse {
  method: BacktestMethod;
  confidence_level: number;
  lookback_window: number;
  total_returns: number;
  tested_observations: number;
  portfolio_value: number;
  kupiec: KupiecTestDto;
  christoffersen: ChristoffersenTestDto;
  es_diagnostics: EsBacktestDiagnosticsDto;
  timeline: RollingBacktestPointDto[];
  methodology_notes: string[];
}

export interface ModelBenchmarkRowDto {
  model_id: string;
  model_name: string;
  regime: string;
  exercise_style: string;
  reference_model: string;
  price: number;
  abs_diff_vs_reference: number;
  rel_diff_pct: number | null;
  numerical_error_estimate: number | null;
  runtime_ms: number;
  convergence_status: string;
  assumptions: string;
}

export interface CrossModelBenchmarkResponse {
  option_type: OptionType;
  bsm_european_price: number;
  crr_american_price: number;
  heston_cf_price: number;
  rows: ModelBenchmarkRowDto[];
  compatibility_notes: string[];
}

export type RollingBacktestPositions = PortfolioPosition[];
