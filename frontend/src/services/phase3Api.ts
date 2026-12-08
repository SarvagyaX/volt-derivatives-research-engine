import { ApiError } from '@/services/api';
import type { OptionType } from '@/types/api';
import type { ExperimentRecordDto, PortfolioPosition } from '@/types/phase2';
import type {
  BacktestMethod,
  CrossModelBenchmarkResponse,
  HestonCalibrateResponse,
  HestonParamsDto,
  HestonPriceResponse,
  OptionChainInspectResponse,
  RollingBacktestResponse,
  SsviFitResultDto,
  SsviObservationInput,
} from '@/types/phase3';

const API_BASE = import.meta.env.VITE_API_BASE_URL || '/api/v1';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers ?? {}),
    },
  });

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (typeof data?.detail === 'string') {
        detail = data.detail;
      } else if (Array.isArray(data?.detail)) {
        detail = data.detail
          .map((item: { loc?: string[]; msg?: string }) =>
            `${item.loc?.slice(1).join('.') ?? 'input'}: ${item.msg ?? 'invalid'}`,
          )
          .join('; ');
      }
    } catch {
      // ignore JSON parse failure
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export const phase3Api = {
  fitJointSsvi: (params: {
    observations: SsviObservationInput[];
    spot: number;
    rate: number;
    dividend_yield: number;
    enforce_sufficient_conditions: boolean;
  }) =>
    request<SsviFitResultDto>('/surfaces/ssvi-fit', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  priceHeston: (params: {
    spot: number;
    strike: number;
    time_to_maturity: number;
    rate: number;
    dividend_yield: number;
    option_type: OptionType;
    params: HestonParamsDto;
    run_monte_carlo: boolean;
    mc_paths: number;
    mc_steps: number;
    seed: number;
  }) =>
    request<HestonPriceResponse>('/heston/price', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  calibrateHeston: (params: {
    dataset_id?: number;
    underlying?: string;
    observation_date?: string;
    use_synthetic_demo: boolean;
    spot: number;
    rate: number;
    dividend_yield: number;
    initial_guess?: HestonParamsDto;
  }) =>
    request<HestonCalibrateResponse>('/heston/calibrate', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  inspectOptionChain: (
    datasetId: number,
    options?: {
      underlying?: string;
      observation_date?: string;
      extract_iv?: boolean;
      limit?: number;
    },
  ) => {
    const query = new URLSearchParams();
    if (options?.underlying) query.set('underlying', options.underlying);
    if (options?.observation_date) query.set('observation_date', options.observation_date);
    if (options?.extract_iv !== undefined) query.set('extract_iv', String(options.extract_iv));
    if (options?.limit !== undefined) query.set('limit', String(options.limit));
    const qs = query.toString();
    return request<OptionChainInspectResponse>(
      `/datasets/option-chain/${datasetId}/inspect${qs ? `?${qs}` : ''}`,
    );
  },

  runRollingVarBacktest: (params: {
    positions: PortfolioPosition[];
    dataset_id?: number;
    log_returns?: number[];
    dates?: string[];
    confidence_level: number;
    lookback_window: number;
    method: BacktestMethod;
    mc_simulations: number;
    seed: number;
  }) =>
    request<RollingBacktestResponse>('/risk/backtest', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  runCrossModelBenchmark: (params: {
    spot: number;
    strike: number;
    time_to_maturity: number;
    rate: number;
    dividend_yield: number;
    volatility: number;
    option_type: OptionType;
    crr_steps: number;
    mc_paths: number;
    mc_steps: number;
    pde_spot_steps: number;
    pde_time_steps: number;
    heston_kappa: number;
    heston_theta?: number;
    heston_xi: number;
    heston_rho: number;
    seed: number;
  }) =>
    request<CrossModelBenchmarkResponse>('/benchmarks/compare', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  reproduceExperiment: (experimentId: number) =>
    request<ExperimentRecordDto>(`/experiments/${experimentId}/reproduce`, {
      method: 'POST',
    }),

  getExperimentsExportUrl: (format: 'csv' | 'json') =>
    `${API_BASE}/experiments/export?format=${format}`,
};
