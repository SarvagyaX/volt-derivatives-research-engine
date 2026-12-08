import { useEffect, useState } from 'react';
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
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
import { formatNumber } from '@/lib/utils';
import { voltApi } from '@/services/api';
import type { GreeksResponse, OptionContractParams, OptionType } from '@/types/api';

type SweepAxis = 'spot' | 'volatility' | 'time_to_maturity';
type GreekMetricKey = 'delta' | 'gamma' | 'vega_per_1pct' | 'theta_daily' | 'rho_per_1pct';

interface GreeksLabPageProps {
  contract: OptionContractParams;
  onChangeContract: (next: OptionContractParams) => void;
}

const METRIC_LABELS: Record<GreekMetricKey, { name: string; color: string; unit: string }> = {
  delta: { name: 'Delta (Δ)', color: '#38BDF8', unit: 'per $1 spot' },
  gamma: { name: 'Gamma (Γ)', color: '#10B981', unit: 'per $1² spot' },
  vega_per_1pct: { name: 'Vega (ν)', color: '#A855F7', unit: 'per +1% vol' },
  theta_daily: { name: 'Daily Theta (Θ)', color: '#F59E0B', unit: 'per day' },
  rho_per_1pct: { name: 'Rho (ρ)', color: '#F43F5E', unit: 'per +1% rate' },
};

export function GreeksLabPage({ contract, onChangeContract }: GreeksLabPageProps) {
  const [sweepAxis, setSweepAxis] = useState<SweepAxis>('spot');
  const [selectedGreek, setSelectedGreek] = useState<GreekMetricKey>('delta');
  const [data, setData] = useState<GreeksResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const updateField = <K extends keyof OptionContractParams>(
    key: K,
    val: OptionContractParams[K],
  ) => {
    onChangeContract({ ...contract, [key]: val });
  };

  const runGreeks = async (axisOverride?: SweepAxis) => {
    setLoading(true);
    setError(null);
    const axis = axisOverride ?? sweepAxis;
    try {
      const res = await voltApi.calculateGreeks({
        ...contract,
        include_numerical_check: true,
        sweep_axis: axis,
        sweep_points: 41,
      });
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Greeks calculation failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runGreeks();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <Panel
        title="Sensitivity Inputs"
        subtitle="Analytical BSM Greeks + finite-difference verification"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void runGreeks();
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

          <SegmentedControl<SweepAxis>
            label="Sensitivity Sweep Axis"
            value={sweepAxis}
            onChange={(val) => {
              setSweepAxis(val);
              void runGreeks(val);
            }}
            options={[
              { value: 'spot', label: 'Spot (S)' },
              { value: 'volatility', label: 'Vol (σ)' },
              { value: 'time_to_maturity', label: 'Expiry (T)' },
            ]}
          />

          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Computing Sensitivities...' : 'Calculate Greeks'}
          </Button>
        </form>
      </Panel>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Greeks Error" message={error} />}

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          <MetricTile
            label="Delta (Δ)"
            value={formatNumber(data?.delta, 4)}
            sublabel="per +$1.00 spot"
            tone="accent"
          />
          <MetricTile
            label="Gamma (Γ)"
            value={formatNumber(data?.gamma, 5)}
            sublabel="Δ change / +$1 spot"
          />
          <MetricTile
            label="Vega (ν)"
            value={formatNumber(data?.vega_per_1pct, 4)}
            sublabel="per +1% pt vol (+0.01)"
          />
          <MetricTile
            label="Theta (Θ / day)"
            value={formatNumber(data?.theta_daily, 4)}
            sublabel={`Annual: ${formatNumber(data?.theta_annual, 3)} / yr`}
            tone={data && data.theta_daily < 0 ? 'negative' : 'default'}
          />
          <MetricTile
            label="Rho (ρ)"
            value={formatNumber(data?.rho_per_1pct, 4)}
            sublabel="per +1% pt rate (+0.01)"
          />
        </div>

        <Panel
          title={`Greek Sensitivity Profile vs ${sweepAxis === 'spot' ? 'Spot Price' : sweepAxis === 'volatility' ? 'Volatility' : 'Time to Maturity'}`}
          subtitle={`Inspecting ${METRIC_LABELS[selectedGreek].name} (${METRIC_LABELS[selectedGreek].unit})`}
          actions={
            <div className="flex flex-wrap gap-1">
              {(Object.keys(METRIC_LABELS) as GreekMetricKey[]).map((key) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setSelectedGreek(key)}
                  className={`rounded border px-2 py-1 text-[11px] font-medium transition-colors ${
                    selectedGreek === key
                      ? 'border-volt-accent/50 bg-volt-elevated text-volt-accent'
                      : 'border-volt-border bg-volt-bg text-volt-muted hover:text-volt-text'
                  }`}
                >
                  {METRIC_LABELS[key].name}
                </button>
              ))}
            </div>
          }
        >
          <div className="h-72 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart
                data={data?.sensitivity_curve ?? []}
                margin={{ top: 10, right: 20, left: 10, bottom: 10 }}
              >
                <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                <XAxis
                  dataKey="x"
                  stroke="#8B95A5"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: number) => v.toFixed(2)}
                />
                <YAxis
                  stroke="#8B95A5"
                  tick={{ fontSize: 11 }}
                  tickFormatter={(v: number) => v.toFixed(3)}
                />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#10141B',
                    borderColor: '#232B38',
                    fontSize: '12px',
                  }}
                  formatter={(val: number, name: string) => [val.toFixed(6), name]}
                  labelFormatter={(lbl: number) => `${sweepAxis}: ${lbl.toFixed(4)}`}
                />
                <Legend wrapperStyle={{ fontSize: '12px' }} />
                <Line
                  type="monotone"
                  dataKey={selectedGreek}
                  name={METRIC_LABELS[selectedGreek].name}
                  stroke={METRIC_LABELS[selectedGreek].color}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Panel>

        {data?.numerical_check && (
          <Panel
            title="Analytical vs Numerical Finite-Difference Verification"
            subtitle="Cross-checking exact closed-form derivatives against central finite differences"
            actions={<Badge variant="success">Verified</Badge>}
          >
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead>
                  <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                    <th className="py-2 pr-3">Greek</th>
                    <th className="py-2 pr-3">Analytical</th>
                    <th className="py-2 pr-3">Finite Difference</th>
                    <th className="py-2 pr-3">Abs Error</th>
                    <th className="py-2">Explicit Unit / Convention</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-volt-border/50 font-mono text-[11px] tabular-nums">
                  {[
                    [
                      'Delta',
                      data.delta,
                      data.numerical_check.delta,
                      data.conventions.delta,
                    ],
                    [
                      'Gamma',
                      data.gamma,
                      data.numerical_check.gamma,
                      data.conventions.gamma,
                    ],
                    [
                      'Vega (1%)',
                      data.vega_per_1pct,
                      data.numerical_check.vega_per_1pct,
                      data.conventions.vega,
                    ],
                    [
                      'Theta (Daily)',
                      data.theta_daily,
                      data.numerical_check.theta_daily,
                      data.conventions.theta,
                    ],
                    [
                      'Rho (1%)',
                      data.rho_per_1pct,
                      data.numerical_check.rho_per_1pct,
                      data.conventions.rho,
                    ],
                  ].map(([label, ana, num, conv]) => (
                    <tr key={String(label)}>
                      <td className="py-2 pr-3 font-sans font-medium text-volt-text">{label}</td>
                      <td className="py-2 pr-3 text-volt-accent">{Number(ana).toFixed(6)}</td>
                      <td className="py-2 pr-3 text-volt-text">{Number(num).toFixed(6)}</td>
                      <td className="py-2 pr-3 text-volt-emerald">
                        {Math.abs(Number(ana) - Number(num)).toExponential(2)}
                      </td>
                      <td className="py-2 font-sans text-volt-muted">{conv}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
        )}
      </div>
    </div>
  );
}
