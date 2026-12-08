import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '@/App';

const MOCK_OVERVIEW = {
  engine_status: 'operational',
  version: '0.2.0',
  supported_models: ['SVI Surface', 'Monte Carlo', 'LSMC', 'Crank-Nicolson', 'Portfolio Risk', 'VaR/ES'],
  datasets_count: 2,
  recent_calculations: [],
  sample_scenarios: [],
};

const MOCK_SURFACE = {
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
  arbitrage_report: {
    calendar_arbitrage_free: true,
    calendar_violations: [],
    butterfly_violations_by_maturity: {},
    extrapolation_warnings: [],
    overall_warnings: [],
  },
  methodology_notes: ['PCHIP total variance'],
};

const MOCK_MC = {
  option_type: 'call',
  paths: 20000,
  steps: 50,
  seed: 42,
  bsm_benchmark: 10.9532,
  standard: { method: 'standard', price: 10.96, standard_error: 0.10, ci_95_low: 10.76, ci_95_high: 11.16, pricing_error_vs_bsm: 0.0068, variance_reduction_ratio: 1, variance_reduction_improved: false },
  antithetic: { method: 'antithetic', price: 10.95, standard_error: 0.06, ci_95_low: 10.83, ci_95_high: 11.07, pricing_error_vs_bsm: -0.0032, variance_reduction_ratio: 2.78, variance_reduction_improved: true },
  control_variate: { method: 'control_variate', price: 10.954, standard_error: 0.03, ci_95_low: 10.89, ci_95_high: 11.01, pricing_error_vs_bsm: 0.0008, variance_reduction_ratio: 11.1, variance_reduction_improved: true },
  control_variate_beta: 0.61,
  convergence_series: [{ paths: 2000, standard_price: 11.0, antithetic_price: 10.96, control_variate_price: 10.95, standard_se: 0.3, antithetic_se: 0.2, control_variate_se: 0.1 }],
  terminal_spot_histogram: [{ bin_center: 100, count: 1500 }],
  notes: ['Risk-neutral GBM'],
};

const MOCK_LSMC = {
  option_type: 'put',
  price: 17.98,
  standard_error: 0.05,
  ci_95_low: 17.88,
  ci_95_high: 18.08,
  paths: 20000,
  steps: 50,
  basis: 'laguerre',
  degree: 3,
  antithetic: true,
  seed: 42,
  early_exercise_path_fraction: 0.42,
  exercised_at_t0: false,
  crr_american_benchmark: 18.01,
  bsm_european_benchmark: 14.56,
  early_exercise_premium_vs_bsm: 3.42,
  diff_vs_crr_american: -0.03,
  convergence_series: [{ paths: 5000, lsmc_price: 17.95, standard_error: 0.09 }],
  notes: ['Laguerre basis regression'],
};

const MOCK_PDE = {
  option_type: 'call',
  exercise_style: 'european',
  price: 10.951,
  spot_steps: 160,
  time_steps: 160,
  s_max: 350,
  ds: 2.1875,
  dt: 0.00625,
  bsm_european_benchmark: 10.9532,
  crr_benchmark: 10.9412,
  error_vs_bsm: -0.0022,
  error_vs_crr: 0.0098,
  grid_peclet_max: 0.48,
  rannacher_smoothing_used: true,
  convergence_series: [{ spot_steps: 40, time_steps: 40, pde_price: 10.92, error_vs_bsm: -0.03, error_vs_crr: -0.02 }],
  value_profile: [{ spot: 100, option_value: 10.95, intrinsic_value: 0 }],
  boundary_assumptions: ['Dirichlet BCs'],
  notes: ['Rannacher smoothing enabled'],
};

const MOCK_PORTFOLIO = {
  total_value: 1250,
  total_unrealized_pnl: 110,
  has_multiple_underlyings: false,
  has_mixed_maturities: true,
  aggregated_delta: 85.4,
  aggregated_dollar_delta: 8540,
  aggregated_gamma: 2.1,
  aggregated_vega_per_1pct: 48.2,
  aggregated_theta_daily: -2.4,
  aggregated_rho_per_1pct: 31.0,
  positions: [
    { position_id: 'POS-1', underlying: 'EQ_A', instrument_type: 'call', side: 'long', quantity: 2, multiplier: 100, unit_price: 7.5, market_value: 1500, unrealized_pnl: 60, delta: 110, dollar_delta: 11000, gamma: 3, vega_per_1pct: 60, theta_daily: -3, rho_per_1pct: 40, value_share_abs_pct: 80 },
  ],
  by_underlying: [{ underlying: 'EQ_A', spot: 100, position_count: 1, market_value: 1500, delta: 110, dollar_delta: 11000, gamma: 3, vega_per_1pct: 60, theta_daily: -3, rho_per_1pct: 40 }],
  scenario: { base_value: 1250, shocked_value: 1020, scenario_pnl: -230, taylor_estimate_pnl: -225, base_delta: 85.4, shocked_delta: 72.1, base_gamma: 2.1, shocked_gamma: 2.4, base_vega_per_1pct: 48.2, shocked_vega_per_1pct: 51, base_theta_daily: -2.4, shocked_theta_daily: -2.6, base_rho_per_1pct: 31, shocked_rho_per_1pct: 29 },
  spot_curve: [{ spot_shock_pct: 0, reference_spot: 100, theoretical_value: 1250, scenario_pnl: 0, expiration_payoff_pnl: -200 }],
  volatility_curve: [{ vol_shift_pts: 0, portfolio_value: 1250, pnl_vs_base: 0 }],
  stress_matrix_spot_pcts: [-10, 0, 10],
  stress_matrix_vol_pts: [-5, 0, 5],
  stress_matrix: [[-500, -100, 400], [-400, 0, 500], [-250, 150, 700]],
  warnings: [],
  notes: ['BSM position valuation'],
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

const MOCK_EXPS = [
  { id: 1, name: 'MC Run A', category: 'monte_carlo', model: 'GBM', parameters: { paths: 5000 }, dataset_id: null, dataset_checksum: null, results: { price: 10.94 }, diagnostics: {}, warnings: [], software_version: '0.2.0', seed: 42, created_at: '2026-12-08T10:00:00Z' },
  { id: 2, name: 'MC Run B', category: 'monte_carlo', model: 'GBM', parameters: { paths: 20000 }, dataset_id: null, dataset_checksum: null, results: { price: 10.953 }, diagnostics: {}, warnings: [], software_version: '0.2.0', seed: 42, created_at: '2026-12-08T10:05:00Z' },
];

describe('VOLT Phase 2 Quantitative Labs UI', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        const ok = (payload: unknown) =>
          new Response(JSON.stringify(payload), { status: 200, headers: { 'Content-Type': 'application/json' } });
        if (url.endsWith('/overview')) return ok(MOCK_OVERVIEW);
        if (url.includes('/datasets')) return ok([]);
        if (url.endsWith('/surfaces/build')) return ok(MOCK_SURFACE);
        if (url.endsWith('/surfaces/evaluate')) return ok({ query_strike: 100, query_maturity: 0.5, interpolated_iv: 0.225, extrapolated: false, warning: null });
        if (url.endsWith('/monte-carlo/price')) return ok(MOCK_MC);
        if (url.endsWith('/american/longstaff-schwartz')) return ok(MOCK_LSMC);
        if (url.endsWith('/pde/crank-nicolson')) return ok(MOCK_PDE);
        if (url.endsWith('/portfolio/analyze')) return ok(MOCK_PORTFOLIO);
        if (url.endsWith('/risk/var-es')) return ok(MOCK_VAR);
        if (url.endsWith('/experiments/compare')) {
          return ok({ experiments: MOCK_EXPS, parameter_keys: ['paths'], result_keys: ['price'] });
        }
        if (url.includes('/experiments')) return ok(MOCK_EXPS);
        return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders IV Surface Lab with Plotly 3D surface, SVI fit, and interpolator', async () => {
    render(<App />);
    await screen.findByText(/VOLT WORKSTATION/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /IV Surface Lab/i }));

    expect(
      await screen.findByTestId('plotly-iv-surface', {}, { timeout: 5000 }),
    ).toBeInTheDocument();
    expect(screen.getByText(/SYNTHETIC SURFACE DATA ACTIVE/i)).toBeInTheDocument();
    expect(screen.getByText(/SVI Smile Calibration/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Interpolate IV/i }));
    expect(await screen.findByText('22.50%')).toBeInTheDocument();
  });

  it('renders Monte Carlo, Longstaff-Schwartz, and PDE labs with benchmark comparisons', async () => {
    render(<App />);
    await screen.findByText(/VOLT WORKSTATION/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });

    fireEvent.click(within(nav).getByRole('button', { name: /Monte Carlo Lab/i }));
    expect(await screen.findByText('11.10x')).toBeInTheDocument();
    expect(screen.getByText('10.9532')).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /American Options/i }));
    expect(await screen.findByText('17.9800')).toBeInTheDocument();
    expect(screen.getByText('18.0100')).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /PDE Pricing Lab/i }));
    expect(await screen.findByText('10.9510', {}, { timeout: 5000 })).toBeInTheDocument();
    expect(screen.getByText('Rannacher Smooth')).toBeInTheDocument();
  });

  it('renders Portfolio Risk stress heatmap, VaR & ES Lab, and Experiments comparison', async () => {
    render(<App />);
    await screen.findByText(/VOLT WORKSTATION/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });

    fireEvent.click(within(nav).getByRole('button', { name: /Portfolio Risk Lab/i }));
    expect(await screen.findByText(/Spot-Volatility Stress Matrix/i)).toBeInTheDocument();
    expect(screen.getByText('-$230.00')).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /VaR & ES Lab/i }));
    expect(await screen.findByText('$398.00')).toBeInTheDocument();
    expect(screen.getByText('$410.00')).toBeInTheDocument();

    fireEvent.click(within(nav).getByRole('button', { name: /Experiments/i }));
    expect(await screen.findByText('MC Run A')).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText('Select experiment 1'));
    fireEvent.click(screen.getByLabelText('Select experiment 2'));
    fireEvent.click(screen.getByRole('button', { name: /Compare \(2\)/i }));

    await waitFor(() => {
      expect(screen.getByText(/Side-by-Side Experiment Comparison/i)).toBeInTheDocument();
    });
  });
});
