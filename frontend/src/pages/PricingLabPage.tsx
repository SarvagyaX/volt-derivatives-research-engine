import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Legend,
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
import type {
  BinomialResponse,
  BlackScholesResponse,
  ComparePricingResponse,
  ExerciseStyle,
  OptionContractParams,
  OptionType,
} from '@/types/api';

type PricingModelMode = 'compare' | 'black_scholes' | 'binomial';

interface PricingLabPageProps {
  contract: OptionContractParams;
  onChangeContract: (next: OptionContractParams) => void;
}

export function PricingLabPage({ contract, onChangeContract }: PricingLabPageProps) {
  const [modelMode, setModelMode] = useState<PricingModelMode>('compare');
  const [exerciseStyle, setExerciseStyle] = useState<ExerciseStyle>('european');
  const [steps, setSteps] = useState<number>(200);

  const [bsmResult, setBsmResult] = useState<BlackScholesResponse | null>(null);
  const [binResult, setBinResult] = useState<BinomialResponse | null>(null);
  const [cmpResult, setCmpResult] = useState<ComparePricingResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const updateField = <K extends keyof OptionContractParams>(
    key: K,
    val: OptionContractParams[K],
  ) => {
    onChangeContract({ ...contract, [key]: val });
  };

  const runPricing = async () => {
    setLoading(true);
    setError(null);
    try {
      if (modelMode === 'black_scholes') {
        const res = await voltApi.priceBlackScholes(contract);
        setBsmResult(res);
        setBinResult(null);
        setCmpResult(null);
      } else if (modelMode === 'binomial') {
        const res = await voltApi.priceBinomial({
          ...contract,
          exercise_style: exerciseStyle,
          steps,
        });
        setBinResult(res);
        setBsmResult(null);
        setCmpResult(null);
      } else {
        const [bsm, bin, cmp] = await Promise.all([
          voltApi.priceBlackScholes(contract),
          voltApi.priceBinomial({ ...contract, exercise_style: exerciseStyle, steps }),
          voltApi.comparePricing({ ...contract, steps }),
        ]);
        setBsmResult(bsm);
        setBinResult(bin);
        setCmpResult(cmp);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Pricing calculation failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runPricing();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const primaryPrice =
    modelMode === 'binomial'
      ? binResult?.price
      : modelMode === 'black_scholes'
        ? bsmResult?.price
        : cmpResult?.black_scholes_european_price;

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      {/* Parameter Controls */}
      <Panel
        title="Contract & Model Parameters"
        subtitle="Dividend-adjusted BSM & CRR Binomial pricing inputs"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void runPricing();
          }}
          className="space-y-3"
        >
          <SegmentedControl<OptionType>
            label="Option Type"
            value={contract.option_type}
            onChange={(val) => updateField('option_type', val)}
            options={[
              { value: 'call', label: 'Call' },
              { value: 'put', label: 'Put' },
            ]}
          />

          <SegmentedControl<PricingModelMode>
            label="Pricing Engine Mode"
            value={modelMode}
            onChange={(val) => {
              setModelMode(val);
              if (val === 'black_scholes') {
                setExerciseStyle('european');
              }
            }}
            options={[
              { value: 'compare', label: 'Compare Both' },
              { value: 'black_scholes', label: 'BSM' },
              { value: 'binomial', label: 'CRR Tree' },
            ]}
          />

          <SegmentedControl<ExerciseStyle>
            label="Exercise Style"
            value={modelMode === 'black_scholes' ? 'european' : exerciseStyle}
            onChange={(val) => {
              if (modelMode !== 'black_scholes') {
                setExerciseStyle(val);
              }
            }}
            options={[
              { value: 'european', label: 'European' },
              {
                value: 'american',
                label: modelMode === 'black_scholes' ? 'American (CRR)' : 'American',
              },
            ]}
          />

          <div className="grid grid-cols-2 gap-2.5">
            <NumberField
              label="Spot Price (S)"
              unit="$"
              step="any"
              min="0.01"
              value={contract.spot}
              onChange={(e) => updateField('spot', Number(e.target.value))}
            />
            <NumberField
              label="Strike Price (K)"
              unit="$"
              step="any"
              min="0.01"
              value={contract.strike}
              onChange={(e) => updateField('strike', Number(e.target.value))}
            />
            <NumberField
              label="Maturity (T)"
              unit="years"
              step="any"
              min="0"
              max="50"
              value={contract.time_to_maturity}
              onChange={(e) => updateField('time_to_maturity', Number(e.target.value))}
            />
            <NumberField
              label="Volatility (σ)"
              unit="dec"
              step="any"
              min="0"
              max="5"
              value={contract.volatility}
              onChange={(e) => updateField('volatility', Number(e.target.value))}
            />
            <NumberField
              label="Risk-Free Rate (r)"
              unit="dec"
              step="any"
              min="-0.5"
              max="1"
              value={contract.rate}
              onChange={(e) => updateField('rate', Number(e.target.value))}
            />
            <NumberField
              label="Dividend Yield (q)"
              unit="dec"
              step="any"
              min="-0.5"
              max="1"
              value={contract.dividend_yield}
              onChange={(e) => updateField('dividend_yield', Number(e.target.value))}
            />
          </div>

          {modelMode !== 'black_scholes' && (
            <NumberField
              label="CRR Tree Steps (N)"
              unit="steps"
              step="1"
              min="1"
              max="5000"
              value={steps}
              onChange={(e) => setSteps(Math.max(1, Math.round(Number(e.target.value))))}
              hint="Higher N increases European CRR convergence toward Black-Scholes-Merton."
            />
          )}

          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Calculating Valuation...' : 'Run Pricing Engine'}
          </Button>
        </form>
      </Panel>

      {/* Outputs & Convergence */}
      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Pricing Validation Error" message={error} />}

        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <MetricTile
            label={
              modelMode === 'binomial'
                ? `CRR ${exerciseStyle.toUpperCase()} Price`
                : 'BSM European Price'
            }
            value={formatNumber(primaryPrice, 4)}
            sublabel={`${contract.option_type.toUpperCase()} • σ=${formatPct(contract.volatility)}`}
            tone="accent"
          />
          {cmpResult ? (
            <>
              <MetricTile
                label={`CRR European (N=${cmpResult.steps})`}
                value={formatNumber(cmpResult.binomial_european_price, 4)}
                sublabel={`Diff vs BSM: ${cmpResult.european_model_difference >= 0 ? '+' : ''}${formatNumber(cmpResult.european_model_difference, 5)}`}
              />
              <MetricTile
                label={`CRR American (N=${cmpResult.steps})`}
                value={formatNumber(cmpResult.binomial_american_price, 4)}
                sublabel={`Early Exercise Premium: +${formatNumber(cmpResult.american_early_exercise_premium, 4)}`}
                tone={cmpResult.american_early_exercise_premium > 1e-4 ? 'positive' : 'default'}
              />
              <MetricTile
                label="Intrinsic / Time Value"
                value={formatNumber(bsmResult?.intrinsic_value, 4)}
                sublabel={`Time Value: ${formatNumber(bsmResult?.time_value, 4)}`}
              />
            </>
          ) : (
            <>
              <MetricTile
                label="Intrinsic Value"
                value={formatNumber((bsmResult ?? binResult)?.intrinsic_value, 4)}
              />
              <MetricTile
                label="Time Value"
                value={formatNumber((bsmResult ?? binResult)?.time_value, 4)}
              />
              <MetricTile
                label="Boundary Status"
                value={(bsmResult ?? binResult)?.boundary_case ?? 'Interior'}
              />
            </>
          )}
        </div>

        {/* Convergence Chart */}
        {cmpResult && (
          <Panel
            title="CRR Binomial Convergence to Black-Scholes-Merton"
            subtitle="Discrete tree convergence across step counts (N) vs closed-form BSM European benchmark"
            actions={
              <Badge variant="neutral">
                Rel Diff: {cmpResult.european_relative_difference_pct !== null ? `${cmpResult.european_relative_difference_pct.toFixed(4)}%` : '—'}
              </Badge>
            }
          >
            <div className="h-72 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={cmpResult.convergence_series}
                  margin={{ top: 16, right: 24, left: 10, bottom: 22 }}
                >
                  <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="steps"
                    stroke="#8B95A5"
                    tick={{ fontSize: 11 }}
                    label={{ value: 'Tree Steps (N)', position: 'insideBottom', offset: -12, fill: '#8B95A5', fontSize: 11 }}
                  />
                  <YAxis
                    stroke="#8B95A5"
                    tick={{ fontSize: 11 }}
                    domain={['auto', 'auto']}
                    tickFormatter={(v: number) => v.toFixed(3)}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#10141B',
                      borderColor: '#232B38',
                      fontSize: '12px',
                    }}
                    formatter={(val: number, name: string) => [val.toFixed(6), name]}
                    labelFormatter={(lbl) => `Steps N = ${lbl}`}
                  />
                  <Legend verticalAlign="top" align="right" wrapperStyle={{ fontSize: '12px', paddingBottom: '8px' }} />
                  <ReferenceLine
                    y={cmpResult.black_scholes_european_price}
                    stroke="#38BDF8"
                    strokeDasharray="5 5"
                    label={{
                      value: `BSM=${cmpResult.black_scholes_european_price.toFixed(4)}`,
                      fill: '#38BDF8',
                      fontSize: 11,
                      position: 'insideTopLeft',
                    }}
                  />
                  <Line
                    type="monotone"
                    dataKey="european_binomial_price"
                    name="CRR European"
                    stroke="#10B981"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                    isAnimationActive={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="american_binomial_price"
                    name="CRR American"
                    stroke="#F59E0B"
                    strokeWidth={2}
                    dot={{ r: 3 }}
                    isAnimationActive={false}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </Panel>
        )}

        {/* Model Internals & Assumptions */}
        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          {bsmResult && (
            <Panel title="Black-Scholes-Merton Diagnostics">
              <dl className="grid grid-cols-2 gap-y-2 text-xs">
                <dt className="text-volt-muted">d1</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(bsmResult.d1, 6)}</dd>
                <dt className="text-volt-muted">d2</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(bsmResult.d2, 6)}</dd>
                <dt className="text-volt-muted">N(d1)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(bsmResult.nd1, 6)}</dd>
                <dt className="text-volt-muted">N(d2)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(bsmResult.nd2, 6)}</dd>
                <dt className="text-volt-muted">S·exp(-qT)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(bsmResult.discounted_spot, 4)}</dd>
                <dt className="text-volt-muted">K·exp(-rT)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(bsmResult.discounted_strike, 4)}</dd>
              </dl>
            </Panel>
          )}

          {binResult && (
            <Panel title={`CRR Binomial Lattice Diagnostics (${binResult.exercise_style.toUpperCase()})`}>
              <dl className="grid grid-cols-2 gap-y-2 text-xs">
                <dt className="text-volt-muted">Step Size (Δt)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(binResult.dt, 6)} yr</dd>
                <dt className="text-volt-muted">Up Factor (u)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(binResult.u, 6)}</dd>
                <dt className="text-volt-muted">Down Factor (d)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(binResult.d, 6)}</dd>
                <dt className="text-volt-muted">Risk-Neutral Prob (p)</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(binResult.risk_neutral_prob, 6)}</dd>
                <dt className="text-volt-muted">Early Exercise Nodes</dt>
                <dd className="text-right font-mono tabular-nums">
                  {binResult.early_exercise_nodes} ({binResult.early_exercise_optimal ? 'Optimal' : 'None'})
                </dd>
                <dt className="text-volt-muted">Tree Step-1 Delta</dt>
                <dd className="text-right font-mono tabular-nums">{formatNumber(binResult.tree_delta, 6)}</dd>
              </dl>
            </Panel>
          )}
        </div>

        {cmpResult && (
          <Panel title="Model Assumptions & Divergence Notes">
            <ul className="space-y-1.5 text-xs text-volt-muted">
              {cmpResult.assumptions.concat(cmpResult.notes).map((note) => (
                <li key={note} className="flex items-start gap-2">
                  <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-volt-accent" />
                  <span>{note}</span>
                </li>
              ))}
            </ul>
          </Panel>
        )}
      </div>
    </div>
  );
}
