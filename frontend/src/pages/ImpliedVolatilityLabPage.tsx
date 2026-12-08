import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { AlertBanner } from '@/components/ui/AlertBanner';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { MetricTile } from '@/components/ui/MetricTile';
import { NumberField } from '@/components/ui/NumberField';
import { Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { formatNumber, formatPct } from '@/lib/utils';
import { voltApi } from '@/services/api';
import type { ImpliedVolatilityResponse, OptionType } from '@/types/api';

export function ImpliedVolatilityLabPage() {
  const [optionType, setOptionType] = useState<OptionType>('call');
  const [marketPrice, setMarketPrice] = useState<number>(10.95);
  const [spot, setSpot] = useState<number>(100);
  const [strike, setStrike] = useState<number>(100);
  const [maturity, setMaturity] = useState<number>(1.0);
  const [rate, setRate] = useState<number>(0.05);
  const [dividendYield, setDividendYield] = useState<number>(0.02);
  const [initialGuess, setInitialGuess] = useState<number>(0.25);
  const [tolerance, setTolerance] = useState<number>(1e-8);

  const [result, setResult] = useState<ImpliedVolatilityResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const solve = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await voltApi.solveImpliedVolatility({
        market_price: marketPrice,
        spot,
        strike,
        time_to_maturity: maturity,
        rate,
        dividend_yield: dividendYield,
        option_type: optionType,
        initial_guess: initialGuess,
        tolerance,
        max_iterations: 100,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Implied volatility solve failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void solve();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <Panel
        title="Implied Volatility Inversion Inputs"
        subtitle="Safeguarded Newton-Raphson with Brent fallback & arbitrage bound checks"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void solve();
          }}
          className="space-y-3"
        >
          <SegmentedControl<OptionType>
            label="Option Type"
            value={optionType}
            onChange={setOptionType}
            options={[
              { value: 'call', label: 'Call' },
              { value: 'put', label: 'Put' },
            ]}
          />

          <NumberField
            label="Observed Option Price"
            unit="$"
            step="any"
            min="0"
            value={marketPrice}
            onChange={(e) => setMarketPrice(Number(e.target.value))}
          />

          <div className="grid grid-cols-2 gap-2.5">
            <NumberField
              label="Spot Price (S)"
              unit="$"
              step="any"
              min="0.01"
              value={spot}
              onChange={(e) => setSpot(Number(e.target.value))}
            />
            <NumberField
              label="Strike Price (K)"
              unit="$"
              step="any"
              min="0.01"
              value={strike}
              onChange={(e) => setStrike(Number(e.target.value))}
            />
            <NumberField
              label="Maturity (T)"
              unit="years"
              step="any"
              min="0.001"
              max="50"
              value={maturity}
              onChange={(e) => setMaturity(Number(e.target.value))}
            />
            <NumberField
              label="Risk-Free Rate (r)"
              unit="dec"
              step="any"
              min="-0.5"
              max="1"
              value={rate}
              onChange={(e) => setRate(Number(e.target.value))}
            />
            <NumberField
              label="Dividend Yield (q)"
              unit="dec"
              step="any"
              min="-0.5"
              max="1"
              value={dividendYield}
              onChange={(e) => setDividendYield(Number(e.target.value))}
            />
            <NumberField
              label="Initial Guess (σ₀)"
              unit="dec"
              step="any"
              min="0.01"
              max="5"
              value={initialGuess}
              onChange={(e) => setInitialGuess(Number(e.target.value))}
            />
          </div>

          <NumberField
            label="Convergence Tolerance"
            unit="abs $"
            step="any"
            min="1e-12"
            max="0.01"
            value={tolerance}
            onChange={(e) => setTolerance(Number(e.target.value))}
          />

          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Solving Implied Volatility...' : 'Solve Implied Volatility'}
          </Button>
        </form>
      </Panel>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Input Validation Error" message={error} />}

        {result && !result.converged && (
          <AlertBanner
            variant="warning"
            title="Implied Volatility Could Not Be Solved"
            message={result.failure_reason ?? 'Solver did not converge within iteration bounds.'}
          />
        )}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricTile
            label="Implied Volatility (σ)"
            value={
              result?.implied_volatility !== null && result?.implied_volatility !== undefined
                ? formatPct(result.implied_volatility, 3)
                : 'No Root'
            }
            sublabel={result?.converged ? 'Converged' : 'Rejected / Failed'}
            tone={result?.converged ? 'accent' : 'negative'}
          />
          <MetricTile
            label="Solver Method"
            value={result?.method_used ?? '—'}
            sublabel={`Iterations: ${result?.iterations ?? 0}`}
          />
          <MetricTile
            label="Pricing Residual"
            value={
              result?.pricing_error !== null && result?.pricing_error !== undefined
                ? result.pricing_error.toExponential(2)
                : '—'
            }
            sublabel={`Tol: ${formatNumber(result?.tolerance, 8)}`}
          />
          <MetricTile
            label="No-Arbitrage Bounds"
            value={
              result
                ? `[${result.lower_bound.toFixed(2)}, ${result.upper_bound.toFixed(2)}]`
                : '—'
            }
            sublabel="European BSM bounds"
          />
        </div>

        <Panel
          title="Theoretical Option Price vs Volatility"
          subtitle="Monotonic BSM mapping used by Newton-Raphson & Brent's method"
          actions={
            result && (
              <Badge variant={result.converged ? 'success' : 'danger'}>
                {result.converged ? 'Root Found' : 'Out of Bounds'}
              </Badge>
            )
          }
        >
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={result?.price_vs_volatility_curve ?? []}
                margin={{ top: 10, right: 20, left: 10, bottom: 10 }}
              >
                <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                <XAxis
                  dataKey="volatility"
                  stroke="#8B95A5"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: number) => `${(v * 100).toFixed(0)}%`}
                />
                <YAxis stroke="#8B95A5" tick={{ fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#10141B',
                    borderColor: '#232B38',
                    fontSize: '12px',
                  }}
                  formatter={(val: number) => [`$${val.toFixed(4)}`, 'BSM Price']}
                  labelFormatter={(v: number) => `Volatility: ${(v * 100).toFixed(2)}%`}
                />
                <ReferenceLine
                  y={marketPrice}
                  stroke="#F59E0B"
                  strokeDasharray="4 4"
                  label={{
                    value: `Market=$${marketPrice.toFixed(2)}`,
                    fill: '#F59E0B',
                    fontSize: 11,
                    position: 'insideTopLeft',
                  }}
                />
                <Line
                  type="monotone"
                  dataKey="theoretical_price"
                  stroke="#38BDF8"
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>
      </div>
    </div>
  );
}
