import { ApiError } from '@/services/api';
import type { DatasetMetadata, ExerciseStyle, OptionType } from '@/types/api';
import type {
  CrankNicolsonResponse,
  ExperimentCompareResponse,
  ExperimentRecordDto,
  LongstaffSchwartzResponse,
  MonteCarloResponse,
  PortfolioAnalyzeResponse,
  PortfolioPosition,
  PortfolioVarResponse,
  ScenarioShock,
  SurfaceBuildResponse,
  SurfaceEvaluateResponse,
  SurfaceQuoteInput,
} from '@/types/phase2';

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

export const phase2Api = {
  buildSurface: (params: {
    dataset_id?: number;
    underlying?: string;
    observation_date?: string;
    use_synthetic_demo?: boolean;
    spot?: number;
    rate?: number;
    dividend_yield?: number;
    quotes?: SurfaceQuoteInput[];
    strike_grid_points?: number;
    fit_svi_slices?: boolean;
    fit_joint_ssvi?: boolean;
    enforce_ssvi_constraints?: boolean;
    synthetic_skew_slope?: number;
    synthetic_curvature?: number;
    synthetic_base_atm_vol?: number;
  }) =>
    request<SurfaceBuildResponse>('/surfaces/build', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  evaluateSurfacePoint: (params: {
    dataset_id?: number;
    use_synthetic_demo?: boolean;
    spot?: number;
    rate?: number;
    dividend_yield?: number;
    query_strike: number;
    query_maturity: number;
  }) =>
    request<SurfaceEvaluateResponse>('/surfaces/evaluate', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  uploadOptionChainCsv: (
    file: File,
    sourceDescription: string,
    preferredPriceSource: 'mid' | 'last',
  ) => {
    const form = new FormData();
    form.append('file', file);
    form.append('source_description', sourceDescription);
    form.append('preferred_price_source', preferredPriceSource);
    return request<DatasetMetadata>('/datasets/option-chain/upload', {
      method: 'POST',
      body: form,
    });
  },

  generateSyntheticOptionChain: (
    spot = 100,
    rate = 0.04,
    dividendYield = 0.015,
    multiAsset = false,
  ) =>
    request<DatasetMetadata>(
      `/datasets/option-chain/synthetic?spot=${spot}&rate=${rate}&dividend_yield=${dividendYield}&multi_asset=${multiAsset}`,
      { method: 'POST' },
    ),

  listDatasetsByType: (datasetType?: string) =>
    request<DatasetMetadata[]>(
      datasetType ? `/datasets?dataset_type=${encodeURIComponent(datasetType)}` : '/datasets',
    ),

  priceMonteCarlo: (params: {
    spot: number;
    strike: number;
    time_to_maturity: number;
    rate: number;
    dividend_yield: number;
    volatility: number;
    option_type: OptionType;
    paths: number;
    steps: number;
    seed: number;
  }) =>
    request<MonteCarloResponse>('/monte-carlo/price', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  priceLongstaffSchwartz: (params: {
    spot: number;
    strike: number;
    time_to_maturity: number;
    rate: number;
    dividend_yield: number;
    volatility: number;
    option_type: OptionType;
    paths: number;
    steps: number;
    basis: 'laguerre' | 'polynomial';
    degree: number;
    antithetic: boolean;
    seed: number;
  }) =>
    request<LongstaffSchwartzResponse>('/american/longstaff-schwartz', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  priceCrankNicolsonPde: (params: {
    spot: number;
    strike: number;
    time_to_maturity: number;
    rate: number;
    dividend_yield: number;
    volatility: number;
    option_type: OptionType;
    exercise_style: ExerciseStyle;
    spot_steps: number;
    time_steps: number;
    s_max_multiplier: number;
  }) =>
    request<CrankNicolsonResponse>('/pde/crank-nicolson', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  analyzePortfolio: (params: {
    positions: PortfolioPosition[];
    scenario_shock?: ScenarioShock;
  }) =>
    request<PortfolioAnalyzeResponse>('/portfolio/analyze', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  computeVarEs: (params: {
    positions: PortfolioPosition[];
    confidence_level: number;
    horizon_days: number;
    simulations: number;
    seed: number;
    dataset_id?: number;
    annual_factor_vol_override?: Record<string, number>;
  }) =>
    request<PortfolioVarResponse>('/risk/var-es', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  createExperiment: (params: {
    name: string;
    category: string;
    model: string;
    parameters: Record<string, unknown>;
    results: Record<string, unknown>;
    diagnostics?: Record<string, unknown>;
    warnings?: string[];
    dataset_id?: number | null;
    software_version?: string;
    seed?: number | null;
    runtime_ms?: number | null;
  }) =>
    request<ExperimentRecordDto>('/experiments', {
      method: 'POST',
      body: JSON.stringify(params),
    }),

  listExperiments: (category?: string) =>
    request<ExperimentRecordDto[]>(
      category ? `/experiments?category=${encodeURIComponent(category)}` : '/experiments',
    ),

  compareExperiments: (experimentIds: number[]) =>
    request<ExperimentCompareResponse>('/experiments/compare', {
      method: 'POST',
      body: JSON.stringify({ experiment_ids: experimentIds }),
    }),
};
