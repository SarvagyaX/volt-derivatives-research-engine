import type {
  BinomialResponse,
  BlackScholesResponse,
  ComparePricingResponse,
  DatasetMetadata,
  ExerciseStyle,
  GreeksResponse,
  HistoricalVolatilityResponse,
  ImpliedVolatilityResponse,
  OptionContractParams,
  OverviewSummaryResponse,
  StrategyLeg,
  StrategyPayoffResponse,
  StrategyPreset,
} from '@/types/api';

const RAW_API_BASE = ((import.meta.env.VITE_API_BASE_URL as string | undefined) || '').replace(/\/+$/, '');
export const API_BASE = RAW_API_BASE
  ? RAW_API_BASE.endsWith('/api/v1')
    ? RAW_API_BASE
    : `${RAW_API_BASE}/api/v1`
  : '/api/v1';

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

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

export const voltApi = {
  getOverview: () => request<OverviewSummaryResponse>('/overview'),

  priceBlackScholes: (params: OptionContractParams) =>
    request<BlackScholesResponse>('/pricing/black-scholes', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  priceBinomial: (
    params: OptionContractParams & { exercise_style: ExerciseStyle; steps: number },
  ) =>
    request<BinomialResponse>('/pricing/binomial', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  comparePricing: (params: OptionContractParams & { steps: number }) =>
    request<ComparePricingResponse>('/pricing/compare', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  calculateGreeks: (
    params: OptionContractParams & {
      include_numerical_check?: boolean;
      sweep_axis?: 'spot' | 'volatility' | 'time_to_maturity';
      sweep_min?: number;
      sweep_max?: number;
      sweep_points?: number;
    },
  ) =>
    request<GreeksResponse>('/greeks/calculate', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  solveImpliedVolatility: (params: {
    market_price: number;
    spot: number;
    strike: number;
    time_to_maturity: number;
    rate: number;
    dividend_yield: number;
    option_type: 'call' | 'put';
    tolerance?: number;
    max_iterations?: number;
    initial_guess?: number;
  }) =>
    request<ImpliedVolatilityResponse>('/implied-volatility/solve', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  getStrategyPresets: (spot = 100, multiplier = 100) =>
    request<{ presets: StrategyPreset[] }>(
      `/strategies/presets?spot=${encodeURIComponent(spot)}&multiplier=${encodeURIComponent(multiplier)}`,
    ),

  analyzeStrategyPayoff: (params: {
    strategy_name: string;
    legs: StrategyLeg[];
    min_spot: number;
    max_spot: number;
    points?: number;
  }) =>
    request<StrategyPayoffResponse>('/strategies/payoff', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  listDatasets: () => request<DatasetMetadata[]>('/datasets'),

  uploadDatasetCsv: (file: File, sourceDescription: string) => {
    const form = new FormData();
    form.append('file', file);
    form.append('source_description', sourceDescription);
    return request<DatasetMetadata>('/datasets/upload', {
      method: 'POST',
      body: form,
    });
  },

  generateSyntheticDataset: (params: {
    regime: 'low_vol' | 'moderate_vol' | 'high_vol_shock';
    days: number;
    initial_spot: number;
    seed: number;
  }) =>
    request<DatasetMetadata>('/datasets/synthetic', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  computeHistoricalVolatility: (params: {
    dataset_id: number;
    windows: number[];
    annualization_factor: number;
    use_sample_std: boolean;
  }) =>
    request<HistoricalVolatilityResponse>('/volatility/historical', {
      method: 'POST',
      body: JSON.stringify(params),
    }),
};
