import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '@/App';

const MOCK_OVERVIEW = {
  engine_status: 'operational',
  version: '0.2.0',
  supported_models: ['Black-Scholes-Merton', 'CRR Binomial Tree'],
  datasets_count: 1,
  recent_calculations: [],
  sample_scenarios: [
    {
      id: 'atm-equity-call',
      label: 'ATM Equity Call (Synthetic Reference)',
      description: 'Reference ATM 1Y call',
      is_synthetic: true,
      spot: 100,
      strike: 100,
      time_to_maturity: 1,
      rate: 0.05,
      dividend_yield: 0.02,
      volatility: 0.25,
      option_type: 'call',
    },
  ],
};

const MOCK_BSM = {
  model: 'Black-Scholes-Merton',
  exercise_style: 'european',
  option_type: 'call',
  price: 10.9532,
  d1: 0.245,
  d2: -0.005,
  nd1: 0.5968,
  nd2: 0.498,
  discounted_spot: 98.0199,
  discounted_strike: 95.1229,
  intrinsic_value: 0,
  time_value: 10.9532,
  boundary_case: null,
};

const MOCK_BIN = {
  model: 'CRR Binomial Tree',
  option_type: 'call',
  exercise_style: 'european',
  price: 10.9412,
  steps: 200,
  dt: 0.005,
  u: 1.0178,
  d: 0.9825,
  risk_neutral_prob: 0.5011,
  early_exercise_nodes: 0,
  early_exercise_optimal: false,
  intrinsic_value: 0,
  time_value: 10.9412,
  tree_delta: 0.596,
  boundary_case: null,
};

const MOCK_CMP = {
  black_scholes_european_price: 10.9532,
  binomial_european_price: 10.9412,
  binomial_american_price: 10.961,
  european_model_difference: -0.012,
  european_relative_difference_pct: 0.1095,
  american_early_exercise_premium: 0.0198,
  steps: 200,
  convergence_series: [
    { steps: 10, european_binomial_price: 10.75, american_binomial_price: 10.78, european_error_vs_bsm: -0.2032, early_exercise_premium: 0.03 },
    { steps: 200, european_binomial_price: 10.9412, american_binomial_price: 10.961, european_error_vs_bsm: -0.012, early_exercise_premium: 0.0198 },
  ],
  assumptions: ['Constant volatility'],
  notes: ['European CRR converges to BSM'],
};

const MOCK_GREEKS = {
  option_type: 'call',
  theoretical_price: 10.9532,
  delta: 0.585,
  gamma: 0.0152,
  vega_per_1pct: 0.378,
  vega_per_unit: 37.8,
  theta_daily: -0.0172,
  theta_annual: -6.278,
  rho_per_1pct: 0.475,
  rho_per_unit: 47.5,
  boundary_case: null,
  conventions: {
    delta: 'per +1.00 spot',
    gamma: 'per +1.00 spot^2',
    vega: 'per +1 percentage-point (+0.01) vol',
    theta: 'daily (annual / 365)',
    rho: 'per +1 percentage-point (+0.01) rate',
  },
  numerical_check: {
    delta: 0.585,
    gamma: 0.0152,
    vega_per_1pct: 0.378,
    theta_daily: -0.0172,
    theta_annual: -6.278,
    rho_per_1pct: 0.475,
  },
  sweep_axis: 'spot',
  sensitivity_curve: [
    { x: 80, price: 2.1, delta: 0.2, gamma: 0.01, vega_per_1pct: 0.2, theta_daily: -0.01, rho_per_1pct: 0.1 },
    { x: 100, price: 10.95, delta: 0.585, gamma: 0.0152, vega_per_1pct: 0.378, theta_daily: -0.0172, rho_per_1pct: 0.475 },
  ],
};

const MOCK_IV_OK = {
  implied_volatility: 0.25,
  converged: true,
  method_used: 'newton_raphson',
  iterations: 4,
  pricing_error: 1e-10,
  tolerance: 1e-8,
  lower_bound: 2.897,
  upper_bound: 98.02,
  failure_reason: null,
  price_vs_volatility_curve: [
    { volatility: 0.1, theoretical_price: 5.1 },
    { volatility: 0.25, theoretical_price: 10.95 },
  ],
};

const MOCK_IV_FAIL = {
  implied_volatility: null,
  converged: false,
  method_used: 'rejected_arbitrage_bound',
  iterations: 0,
  pricing_error: null,
  tolerance: 1e-8,
  lower_bound: 2.897,
  upper_bound: 98.02,
  failure_reason: 'Market price exceeds European upper bound.',
  price_vs_volatility_curve: [{ volatility: 0.1, theoretical_price: 5.1 }],
};

const MOCK_PRESETS = {
  presets: [
    {
      preset_id: 'iron_condor',
      strategy_name: 'Iron Condor',
      legs: [
        { instrument_type: 'put', side: 'long', quantity: 1, multiplier: 100, strike: 85, premium: 1.1, entry_price: null },
        { instrument_type: 'put', side: 'short', quantity: 1, multiplier: 100, strike: 95, premium: 2.9, entry_price: null },
      ],
    },
  ],
};

const MOCK_PAYOFF = {
  strategy_name: 'Iron Condor',
  legs: MOCK_PRESETS.presets[0].legs,
  net_option_premium: 370,
  premium_cashflow_label: 'Net Credit Received',
  breakeven_points: [91.3, 108.7],
  max_profit: 370,
  max_loss: -630,
  is_max_profit_unbounded: false,
  is_max_loss_unbounded: false,
  curve: [
    { spot: 80, expiration_payoff: -1000, net_pnl: -630 },
    { spot: 100, expiration_payoff: 0, net_pnl: 370 },
  ],
  notes: ['All option contract multipliers are applied explicitly per leg.'],
};

const MOCK_CSV_META = {
  id: 2,
  name: 'prices.csv',
  dataset_type: 'historical_prices',
  data_frequency: 'daily',
  source_description: 'User uploaded',
  data_mode: 'user_imported',
  is_synthetic: false,
  row_count: 10,
  start_date: '2026-01-01',
  end_date: '2026-01-14',
  sha256_checksum: 'deadbeef12345678',
  warnings: [],
  uploaded_at: '2026-12-08T12:00:00Z',
};

const MOCK_HV = {
  dataset: MOCK_CSV_META,
  observations_count: 10,
  returns_count: 9,
  annualization_factor: 252,
  estimator: 'sample_std (ddof=1)',
  ddof: 1,
  full_sample_daily_vol: 0.0138,
  full_sample_annualized_vol: 0.219,
  mean_daily_log_return: 0.0003,
  windows: [10, 21, 63],
  window_summaries: [
    { window: 10, latest_annualized_vol: 0.21, mean_annualized_vol: 0.22, min_annualized_vol: 0.14, max_annualized_vol: 0.31, valid_points: 1 },
  ],
  series: [
    { date: '2026-01-01', price: 100, log_return: null, rolling_vols: { '10': null, '21': null, '63': null } },
    { date: '2026-01-14', price: 104, log_return: 0.01, rolling_vols: { '10': 0.21, '21': null, '63': null } },
  ],
  methodology_notes: ['HV = std(log returns) * sqrt(252)'],
};

describe('VOLT Phase 1 Core Labs UI', () => {
  beforeEach(() => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        const ok = (payload: unknown) =>
          new Response(JSON.stringify(payload), {
            status: 200,
            headers: { 'Content-Type': 'application/json' },
          });
        if (url.endsWith('/overview')) return ok(MOCK_OVERVIEW);
        if (url.endsWith('/pricing/black-scholes')) return ok(MOCK_BSM);
        if (url.endsWith('/pricing/binomial')) return ok(MOCK_BIN);
        if (url.endsWith('/pricing/compare')) return ok(MOCK_CMP);
        if (url.endsWith('/greeks/calculate')) return ok(MOCK_GREEKS);
        if (url.endsWith('/implied-volatility/solve')) {
          const body = JSON.parse(String(init?.body ?? '{}')) as { market_price?: number };
          return ok((body.market_price ?? 0) > 98 ? MOCK_IV_FAIL : MOCK_IV_OK);
        }
        if (url.includes('/strategies/presets')) return ok(MOCK_PRESETS);
        if (url.endsWith('/strategies/payoff')) return ok(MOCK_PAYOFF);
        if (url.endsWith('/datasets')) return ok([]);
        if (url.endsWith('/datasets/upload')) return ok(MOCK_CSV_META);
        if (url.endsWith('/volatility/historical')) return ok(MOCK_HV);
        return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 });
      }),
    );
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('submits Pricing Lab form with non-step-aligned inputs (S=82, N=300)', async () => {
    render(<App />);
    await screen.findByText(/ATM Equity Call/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /^Pricing Lab/i }));

    expect(await screen.findByText('10.9532', {}, { timeout: 5000 })).toBeInTheDocument();
    const spotInput = screen.getByLabelText(/Spot Price/i);
    const stepsInput = screen.getByLabelText(/CRR Tree Steps/i);
    fireEvent.change(spotInput, { target: { value: '82' } });
    fireEvent.change(stepsInput, { target: { value: '300' } });
    fireEvent.click(screen.getByRole('button', { name: /Run Pricing Engine/i }));

    await waitFor(() => {
      expect(vi.mocked(fetch)).toHaveBeenCalledWith(
        expect.stringContaining('/pricing/compare'),
        expect.objectContaining({
          body: expect.stringContaining('"steps":300'),
        }),
      );
    });
  });

  it('displays Greeks values with explicit percentage-point and daily units', async () => {
    render(<App />);
    await screen.findByText(/ATM Equity Call/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /Greeks Lab/i }));

    expect(await screen.findByText(/Analytical vs Numerical Finite-Difference/i)).toBeInTheDocument();
    expect(screen.getByText(/per \+1% pt vol \(\+0\.01\)/i)).toBeInTheDocument();
    expect(screen.getByText(/per \+1% pt rate \(\+0\.01\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Theta \(Θ \/ day\)/i)).toBeInTheDocument();
  });

  it('handles Implied Volatility convergence and arbitrage-bound rejection states', async () => {
    render(<App />);
    await screen.findByText(/ATM Equity Call/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /Implied Vol Lab/i }));

    expect(await screen.findByText('25.000%')).toBeInTheDocument();
    const priceInput = screen.getByLabelText(/Observed Option Price/i);
    fireEvent.change(priceInput, { target: { value: '105' } });
    fireEvent.click(screen.getByRole('button', { name: /Solve Implied Volatility/i }));

    expect(await screen.findByText(/Market price exceeds European upper bound/i)).toBeInTheDocument();
  });

  it('renders Volatility Lab empty state and processes CSV upload', async () => {
    const { container } = render(<App />);
    await screen.findByText(/ATM Equity Call/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /Volatility Lab/i }));

    expect(await screen.findByText(/No datasets loaded yet/i)).toBeInTheDocument();

    const fileInput = container.querySelector('input[type="file"]') as HTMLInputElement;
    const csvFile = new File(['date,price\n2026-01-01,100\n2026-01-02,102\n2026-01-03,101\n'], 'prices.csv', {
      type: 'text/csv',
    });
    fireEvent.change(fileInput, { target: { files: [csvFile] } });

    expect(await screen.findByText(/Validated and imported 'prices\.csv'/i)).toBeInTheDocument();
    expect(await screen.findByText('21.90%')).toBeInTheDocument();
  });

  it('displays API validation error alert on 422 response', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: RequestInfo | URL) => {
        if (String(input).endsWith('/overview')) {
          return new Response(JSON.stringify(MOCK_OVERVIEW), { status: 200 });
        }
        return new Response(JSON.stringify({ detail: 'spot must be strictly positive.' }), { status: 422 });
      }),
    );

    render(<App />);
    await screen.findByText(/ATM Equity Call/i);
    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /^Pricing Lab/i }));
    await waitFor(() => {
      expect(screen.getByRole('alert')).toHaveTextContent(/spot must be strictly positive/i);
    });
  });

  it('toggles mobile drawer and adds custom leg in Strategy Lab', async () => {
    render(<App />);
    await screen.findByText(/ATM Equity Call/i);

    fireEvent.click(screen.getByRole('button', { name: /Open navigation/i }));
    expect(screen.getByRole('button', { name: /Close navigation/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Close navigation/i }));

    const nav = screen.getByRole('navigation', { name: 'Primary Navigation' });
    fireEvent.click(within(nav).getByRole('button', { name: /Strategy Lab/i }));
    expect(await screen.findByText(/Option \/ Stock Legs \(2\)/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Add Leg/i }));
    expect(screen.getByText(/Option \/ Stock Legs \(3\)/i)).toBeInTheDocument();
  });
});
