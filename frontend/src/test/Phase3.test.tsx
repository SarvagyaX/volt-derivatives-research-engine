import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '@/App';

const MOCK_OVERVIEW = {
  engine_status: 'operational',
  version: '1.0.0',
  supported_models: ['BSM', 'CRR', 'SVI', 'Joint SSVI', 'Heston SV', 'Rolling Backtest'],
  datasets_count: 2,
  recent_calculations: [],
  sample_scenarios: [],
};

const MOCK_SURFACE_SSVI = {
  spot: 100,
  rate: 0.04,
  dividend_yield: 0.015,
  data_mode: 'synthetic_demo',
  is_synthetic: true,
  extracted_points: [
    { strike: 90, maturity_years: 0.25, market_price: 12, option_type: 'put', implied_volatility: 0.25, converged: true, iterations: 3, pricing_error: 1e-10, method_used: 'newton_raphson', failure_reason: null, log_moneyness: -0.1, total_variance: 0.015 },
  ],
  rejected_count: 0,
  strikes_grid: [90, 100, 110],
  maturities_grid: [0.25, 0.75],
  iv_grid: [
    [0.26, 0.22, 0.20],
    [0.25, 0.23, 0.21],
  ],
  ssvi_iv_grid: [
    [0.259, 0.221, 0.201],
    [0.249, 0.229, 0.211],
  ],
  term_structure: [
    { maturity_years: 0.25, atm_iv: 0.22, skew_90_110: 0.06, min_iv: 0.2, max_iv: 0.26, valid_quotes: 9 },
  ],
  svi_fits: [
    {
      maturity_years: 0.25,
      forward_price: 100.6,
      params: { a: 0.01, b: 0.12, rho: -0.4, m: 0.0, sigma: 0.1 },
      converged: true,
      iterations: 15,
      rmse_total_variance: 1e-5,
      rmse_iv: 0.0005,
      max_abs_iv_error: 0.001,
      points: [{ strike: 100, log_moneyness: 0, observed_iv: 0.22, fitted_iv: 0.2201, observed_total_variance: 0.012, fitted_total_variance: 0.012, iv_residual: 0.0001 }],
      arbitrage: { non_negative_variance: true, min_total_variance: 0.01, butterfly_arbitrage_free: true, min_g_value: 0.42, min_g_log_moneyness: 0, valid_parameter_constraints: true, warnings: [] },
      assumptions: ['Raw SVI'],
    },
  ],
  ssvi_fit: {
    params: { rho: -0.45, eta: 0.62, gamma: 0.35, atm_total_variances: { '0.25': 0.012, '0.75': 0.039 } },
    constrained_mode: true,
    converged: true,
    optimizer_status: 2,
    optimizer_message: 'Converged',
    iterations: 22,
    rmse_total_variance: 8e-6,
    rmse_iv: 0.0004,
    max_abs_iv_error: 0.0008,
    points: [{ maturity_years: 0.25, strike: 100, log_moneyness: 0, observed_iv: 0.22, fitted_iv: 0.2204, observed_total_variance: 0.012, fitted_total_variance: 0.0121, iv_residual: 0.0004 }],
    slice_diagnostics: [{ maturity_years: 0.25, atm_total_variance: 0.012, atm_iv: 0.219, phi_theta: 2.1, sufficient_butterfly_lhs1: 0.036, sufficient_butterfly_lhs2: 0.077, sufficient_butterfly_satisfied: true, numerical_butterfly_free: true, min_g_value: 0.45, min_g_log_moneyness: 0, rmse_iv: 0.0004 }],
    arbitrage_report: {
      constraints_enforced_in_calibration: ['Monotone theta_T <= T2'],
      post_calibration_checks_performed: ['Gatheral g(k) >= 0 grid scan'],
      sufficient_conditions_satisfied: true,
      sufficient_condition_note: 'All Theorem 4.2 bounds satisfied.',
      theta_monotone_non_decreasing: true,
      numerical_calendar_arbitrage_free: true,
      numerical_butterfly_arbitrage_free: true,
      min_calendar_diff: 0.027,
      min_g_value: 0.45,
      unresolved_violations: [],
    },
    assumptions: ['Power-law SSVI'],
  },
  raw_svi_overall_rmse_iv: 0.0005,
  arbitrage_report: {
    calendar_arbitrage_free: true,
    calendar_violations: [],
    butterfly_violations_by_maturity: {},
    extrapolation_warnings: [],
    overall_warnings: [],
  },
  methodology_notes: ['PCHIP + Joint SSVI'],
};

const MOCK_HESTON_PRICE = {
  params: { v0: 0.04, kappa: 2.0, theta: 0.05, xi: 0.35, rho: -0.65 },
  characteristic_function: {
    option_type: 'call',
    price: 9.8123,
    p1: 0.59,
    p2: 0.51,
    integration_error_p1: 1e-8,
    integration_error_p2: 1e-8,
    bsm_equiv_atm_vol_price: 9.95,
    feller_satisfied: true,
    feller_ratio: 1.633,
    runtime_ms: 8.4,
    notes: ['Little Heston Trap CF'],
  },
  monte_carlo: {
    option_type: 'call',
    price: 9.8211,
    standard_error: 0.025,
    ci_95_low: 9.77,
    ci_95_high: 9.87,
    cf_benchmark_price: 9.8123,
    pricing_error_vs_cf: 0.0088,
    paths: 15000,
    steps: 100,
    seed: 42,
    negative_variance_fraction: 0.0,
    feller_satisfied: true,
    feller_ratio: 1.633,
    runtime_ms: 44.1,
    convergence_series: [{ paths: 3750, mc_price: 9.85, standard_error: 0.05 }],
    notes: ['Full-truncation Euler'],
  },
};

const MOCK_HESTON_CAL = {
  is_synthetic: true,
  params: { v0: 0.041, kappa: 2.05, theta: 0.049, xi: 0.34, rho: -0.64 },
  feller_satisfied: true,
  feller_ratio: 1.74,
  converged: true,
  optimizer_status: 2,
  optimizer_message: 'Converged',
  iterations: 18,
  rmse_price: 0.004,
  rmse_iv: 0.0012,
  max_abs_price_error: 0.009,
  runtime_ms: 210,
  points: [{ strike: 100, maturity_years: 0.25, option_type: 'call', market_price: 4.5, model_price: 4.502, price_residual: 0.002, market_iv: 0.20, model_iv: 0.2005 }],
  notes: ['Calibrated to synthetic Heston surface'],
};

const MOCK_DATASETS = [
  {
    id: 7,
    name: 'multi_asset_chain.csv',
    source_description: 'Uploaded CSV',
    data_mode: 'user_csv',
    is_synthetic: false,
    dataset_type: 'option_chain',
    data_frequency: 'daily',
    row_count: 24,
    start_date: '2026-12-01',
    end_date: '2026-12-01',
    sha256_checksum: 'abcdef1234567890',
    warnings: [],
    created_at: '2026-12-08T10:00:00Z',
  },
];

const MOCK_INSPECT = {
  dataset_id: 7,
  name: 'multi_asset_chain.csv',
  data_mode: 'user_csv',
  is_synthetic: false,
  sha256_checksum: 'abcdef1234567890',
  underlyings: ['ALPHA', 'BETA'],
  observation_dates: ['2026-12-01'],
  underlying_counts: { ALPHA: 12, BETA: 12 },
  total_contracts: 24,
  filtered_contracts: 12,
  valid_iv_count: 12,
  contracts: [
    {
      observation_date: '2026-12-01',
      underlying: 'ALPHA',
      spot: 100,
      strike: 100,
      expiry: '2027-03-01',
      maturity_years: 0.25,
      option_type: 'call',
      bid: 4.9,
      ask: 5.1,
      mid_price: 5.0,
      last_price: 5.0,
      selected_price: 5.0,
      price_source_used: 'mid',
      volume: 150,
      open_interest: 900,
      rate: 0.04,
      dividend_yield: 0.01,
      implied_volatility: 0.2345,
      iv_converged: true,
      iv_error: null,
    },
  ],
};

const MOCK_VAR = {
  portfolio_value: 11500,
  confidence_level: 0.95,
  horizon_days: 1,
  simulations: 10000,
  seed: 42,
  underlyings_count: 1,
  historical: null,
  parametric: { method: 'parametric_delta_normal', var: 410, expected_shortfall: 515, mean_pnl: -2, std_pnl: 248, var_pct_of_abs_value: 3.56, notes: ['Normal assumption'] },
  monte_carlo: { method: 'monte_carlo_full_repricing', var: 398, expected_shortfall: 495, mean_pnl: 1, std_pnl: 244, var_pct_of_abs_value: 3.46, notes: ['Full BSM repricing'] },
  loss_histogram: [{ loss_center: 100, count: 400 }],
  backtest: null,
  methodology_notes: ['Loss is positive'],
};

const MOCK_BACKTEST = {
  method: 'historical',
  confidence_level: 0.95,
  lookback_window: 60,
  total_returns: 180,
  tested_observations: 120,
  portfolio_value: 11500,
  kupiec: { observations: 120, exceptions: 6, expected_exceptions: 6.0, observed_rate: 0.05, expected_rate: 0.05, lr_uc: 0.0, p_value: 1.0, reject_at_5pct: false, interpretation: 'Well calibrated coverage.' },
  christoffersen: { n00: 108, n01: 6, n10: 6, n11: 0, pi0: 0.052, pi1: 0.0, pi_unconditional: 0.05, lr_ind: 0.65, p_value_ind: 0.42, reject_ind_at_5pct: false, lr_cc: 0.65, p_value_cc: 0.72, reject_cc_at_5pct: false, interpretation: 'No significant clustering.' },
  es_diagnostics: { exception_count: 6, mean_realized_exception_loss: 480, mean_predicted_es_on_exceptions: 470, realized_to_predicted_es_ratio: 1.021, acerbi_z2_statistic: -0.02, interpretation: 'Tail ES severity aligns with model.', caveat: 'Conditional on sample exceptions.' },
  timeline: [{ index: 60, date: 't+60', realized_return: -0.01, realized_loss: 115, predicted_var: 390, predicted_es: 480, is_exception: false, rolling_exception_rate: 0.0 }],
  methodology_notes: ['Strictly past rolling window'],
};

const MOCK_BENCHMARK = {
  option_type: 'put',
  bsm_european_price: 9.1234,
  crr_american_price: 9.4567,
  heston_cf_price: 9.2100,
  rows: [
    {
      model_id: 'bsm_european',
      model_name: 'Black-Scholes-Merton',
      regime: 'Constant Volatility',
      exercise_style: 'european',
      reference_model: 'Self',
      price: 9.1234,
      abs_diff_vs_reference: 0.0,
      rel_diff_pct: 0.0,
      numerical_error_estimate: 0.0,
      runtime_ms: 0.15,
      convergence_status: 'exact_closed_form',
      assumptions: 'Closed-form BSM',
    },
    {
      model_id: 'crr_american',
      model_name: 'CRR Binomial American (N=300)',
      regime: 'Constant Volatility',
      exercise_style: 'american',
      reference_model: 'Self',
      price: 9.4567,
      abs_diff_vs_reference: 0.0,
      rel_diff_pct: 0.0,
      numerical_error_estimate: null,
      runtime_ms: 1.85,
      convergence_status: 'converged',
      assumptions: 'American lattice',
    },
  ],
  compatibility_notes: ['Constant-vol vs Stochastic-vol separated'],
};

const MOCK_EXPS = [
  { id: 1, name: 'MC Run A', category: 'monte_carlo', model: 'GBM', parameters: { paths: 5000 }, dataset_id: null, dataset_checksum: null, results: { price: 10.94 }, diagnostics: {}, warnings: [], software_version: '1.0.0', seed: 42, runtime_ms: 12.3, created_at: '2026-12-08T10:00:00Z' },
];

describe('VOLT Phase 3 Quantitative & Release Features UI', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const ok = (payload: unknown) =>
          new Response(JSON.stringify(payload), { status: 200, headers: { 'Content-Type': 'application/json' } });

        if (url.endsWith('/overview')) return ok(MOCK_OVERVIEW);
        if (url.includes('/datasets/option-chain/') && url.includes('/inspect')) return ok(MOCK_INSPECT);
        if (url.endsWith('/datasets/option-chain/upload')) {
          return new Response(JSON.stringify({ detail: 'Crossed bid > ask quote on row 2' }), {
            status: 422,
            headers: { 'Content-Type': 'application/json' },
          });
        }
        if (url.includes('/datasets')) return ok(MOCK_DATASETS);
        if (url.endsWith('/surfaces/build')) return ok(MOCK_SURFACE_SSVI);
        if (url.endsWith('/heston/price')) return ok(MOCK_HESTON_PRICE);
        if (url.endsWith('/heston/calibrate')) return ok(MOCK_HESTON_CAL);
        if (url.endsWith('/risk/var-es')) return ok(MOCK_VAR);
        if (url.endsWith('/risk/backtest')) return ok(MOCK_BACKTEST);
        if (url.endsWith('/benchmarks/compare')) return ok(MOCK_BENCHMARK);
        if (url.includes('/experiments/') && url.endsWith('/reproduce')) {
          return ok({ ...MOCK_EXPS[0], id: 2, name: 'MC Run A [Reproduced #1]', runtime_ms: 11.4 });
        }
        if (url.includes('/experiments')) return ok(MOCK_EXPS);
        return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders Heston SV Lab pricing & synthetic calibration', async () => {
    render(<App />);
    await screen.findByText(/VOLT WORKSTATION/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /Heston SV Lab/i }));

    expect(await screen.findByText('$9.8123', {}, { timeout: 6000 })).toBeInTheDocument();
    expect(screen.getByText('1.633x')).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Calibrate Heston to Synthetic Chain/i }));
    expect(await screen.findByText(/CALIBRATED ON SYNTHETIC DEMO QUOTES/i)).toBeInTheDocument();
  });

  it('renders Dataset Manager multi-asset inspection and surfaces malformed CSV validation error', async () => {
    render(<App />);
    await screen.findByText(/VOLT WORKSTATION/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /Dataset Manager/i }));

    expect(await screen.findByText(/Contract-Level Option Chain Inspector/i, {}, { timeout: 6000 })).toBeInTheDocument();
    expect(screen.getByText('23.45%')).toBeInTheDocument();

    const fileInput = screen.getByTestId('option-chain-file-input');
    const badCsv = new File(['bad,csv\n1,2'], 'bad_chain.csv', { type: 'text/csv' });
    fireEvent.change(fileInput, { target: { files: [badCsv] } });

    expect(await screen.findByText(/Crossed bid > ask quote on row 2/i)).toBeInTheDocument();
  });

  it('renders Joint SSVI in IV Surface Lab, Rolling VaR Backtest, Benchmark Lab, and Reproduce Experiment', async () => {
    render(<App />);
    await screen.findByText(/VOLT WORKSTATION/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });

    fireEvent.click(within(nav).getByRole('button', { name: /IV Surface Lab/i }));
    expect(await screen.findByText(/Joint Power-Law SSVI vs Per-Slice Raw SVI/i, {}, { timeout: 6000 })).toBeInTheDocument();
    expect(screen.getByText('Theorem 4.2 Sufficient OK')).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /Benchmark Lab/i }));
    expect((await screen.findAllByText('$9.1234', {}, { timeout: 6000 })).length).toBeGreaterThanOrEqual(1);
    expect(screen.getAllByText('$9.4567').length).toBeGreaterThanOrEqual(1);

    fireEvent.click(within(nav).getByRole('button', { name: /VaR & ES Lab/i }));
    fireEvent.click(await screen.findByRole('button', { name: /Run Rolling Backtest/i }));
    expect(await screen.findByText(/1\.021x/i)).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /Experiments/i }));
    fireEvent.click(await screen.findByRole('button', { name: /Reproduce/i }));
    await waitFor(() => {
      expect(screen.getByText(/Reproduced Experiment #1/i)).toBeInTheDocument();
    });
  });
});
