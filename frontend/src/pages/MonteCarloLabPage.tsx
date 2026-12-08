import { useEffect, useState } from 'react';
import { FlaskConical } from 'lucide-react';
import {
  Bar,
  BarChart,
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
import { formatNumber } from '@/lib/utils';
import { phase2Api } from '@/services/phase2Api';
import type { OptionContractParams, OptionType } from '@/types/api';
import type { MonteCarloResponse } from '@/types/phase2';

interface MonteCarloLabPageProps {
  contract: OptionContractParams;
  onChangeContract: (next: OptionContractParams) => void;
}

export function MonteCarloLabPage({ contract, onChangeContract }: MonteCarloLabPageProps) {
  const [paths, setPaths] = useState(20_000);
  const [steps, setSteps] = useState(50);
  const [seed, setSeed] = useState(42);
  const [result, setResult] = useState<MonteCarloResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const updateField = <K extends keyof OptionContractParams>(key: K, val: OptionContractParams[K]) => {
    onChangeContract({ ...contract, [key]: val });
  };

  const runMc = async () => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase2Api.priceMonteCarlo({
        ...contract,
        paths,
        steps,
        seed,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Monte Carlo simulation failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runMc();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveExperiment = async () => {
    if (!result) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `MC ${result.option_type.toUpperCase()} (${result.paths} paths)`,
        category: 'monte_carlo',
        model: 'GBM Standard vs Antithetic vs Control Variate',
        parameters: { ...contract, paths: result.paths, steps: result.steps },
        results: {
          bsm_benchmark: result.bsm_benchmark,
          standard_price: result.standard.price,
          antithetic_price: result.antithetic.price,
          control_variate_price: result.control_variate.price,
          cv_var_reduction: result.control_variate.variance_reduction_ratio,
        },
        seed: result.seed,
      });
      setNotice(`Saved Experiment #${saved.id} (seed=${result.seed}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save experiment.');
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <Panel
        title="GBM Monte Carlo Configuration"
        subtitle="Risk-neutral simulation with variance reduction & seed reproducibility"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void runMc();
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
            <NumberField label="Spot (S)" unit="$" value={contract.spot} onChange={(e) => updateField('spot', Number(e.target.value))} />
            <NumberField label="Strike (K)" unit="$" value={contract.strike} onChange={(e) => updateField('strike', Number(e.target.value))} />
            <NumberField label="Maturity (T)" unit="yr" value={contract.time_to_maturity} onChange={(e) => updateField('time_to_maturity', Number(e.target.value))} />
            <NumberField label="Volatility (σ)" unit="dec" value={contract.volatility} onChange={(e) => updateField('volatility', Number(e.target.value))} />
            <NumberField label="Rate (r)" unit="dec" value={contract.rate} onChange={(e) => updateField('rate', Number(e.target.value))} />
            <NumberField label="Div Yield (q)" unit="dec" value={contract.dividend_yield} onChange={(e) => updateField('dividend_yield', Number(e.target.value))} />
            <NumberField label="Paths" step="1" min="100" max="200000" value={paths} onChange={(e) => setPaths(Math.round(Number(e.target.value)))} />
            <NumberField label="Time Steps" step="1" min="1" max="500" value={steps} onChange={(e) => setSteps(Math.round(Number(e.target.value)))} />
          </div>
          <NumberField label="Random Seed" step="1" min="0" value={seed} onChange={(e) => setSeed(Math.round(Number(e.target.value)))} />
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Simulating Paths...' : 'Run Monte Carlo Simulation'}
          </Button>
        </form>
      </Panel>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Simulation Error" message={error} />}
        {notice && <AlertBanner variant="info" title="Saved" message={notice} />}

        {result && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetricTile label="Analytical BSM Benchmark" value={formatNumber(result.bsm_benchmark, 4)} tone="accent" />
              <MetricTile label="Standard MC" value={formatNumber(result.standard.price, 4)} sublabel={`SE: ±${formatNumber(result.standard.standard_error, 4)}`} />
              <MetricTile label="Antithetic MC" value={formatNumber(result.antithetic.price, 4)} sublabel={`VR Ratio: ${result.antithetic.variance_reduction_ratio.toFixed(2)}x`} />
              <MetricTile label="Control Variate MC" value={formatNumber(result.control_variate.price, 4)} sublabel={`VR Ratio: ${result.control_variate.variance_reduction_ratio.toFixed(2)}x`} tone="positive" />
            </div>

            <Panel
              title="Estimator & Variance Reduction Comparison"
              actions={
                <Button size="sm" variant="secondary" onClick={() => void saveExperiment()}>
                  <FlaskConical className="h-3.5 w-3.5" /> Save Experiment
                </Button>
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs tabular-nums">
                  <thead>
                    <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                      <th className="py-2 pr-3">Estimator</th>
                      <th className="py-2 pr-3">Price</th>
                      <th className="py-2 pr-3">Std Error</th>
                      <th className="py-2 pr-3">95% CI</th>
                      <th className="py-2 pr-3">Error vs BSM</th>
                      <th className="py-2 text-right">Measured VR</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-volt-border/50">
                    {[result.standard, result.antithetic, result.control_variate].map((est) => (
                      <tr key={est.method}>
                        <td className="py-2 pr-3 font-sans font-medium text-volt-text">{est.method}</td>
                        <td className="py-2 pr-3 text-volt-accent">{est.price.toFixed(4)}</td>
                        <td className="py-2 pr-3">{est.standard_error.toFixed(5)}</td>
                        <td className="py-2 pr-3">[{est.ci_95_low.toFixed(4)}, {est.ci_95_high.toFixed(4)}]</td>
                        <td className="py-2 pr-3">{est.pricing_error_vs_bsm >= 0 ? '+' : ''}{est.pricing_error_vs_bsm.toFixed(5)}</td>
                        <td className="py-2 text-right">
                          <Badge variant={est.variance_reduction_improved ? 'success' : 'neutral'}>
                            {est.variance_reduction_ratio.toFixed(2)}x
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Panel title="Convergence vs Sample Path Count">
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={result.convergence_series}>
                      <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                      <XAxis dataKey="paths" stroke="#8B95A5" tick={{ fontSize: 11 }} />
                      <YAxis stroke="#8B95A5" tick={{ fontSize: 11 }} domain={['auto', 'auto']} />
                      <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                      <Legend wrapperStyle={{ fontSize: '11px' }} />
                      <ReferenceLine y={result.bsm_benchmark} stroke="#38BDF8" strokeDasharray="4 4" />
                      <Line type="monotone" dataKey="standard_price" name="Standard" stroke="#94A3B8" dot={false} isAnimationActive={false} />
                      <Line type="monotone" dataKey="antithetic_price" name="Antithetic" stroke="#F59E0B" dot={false} isAnimationActive={false} />
                      <Line type="monotone" dataKey="control_variate_price" name="Control Variate" stroke="#10B981" dot={false} isAnimationActive={false} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Panel>

              <Panel title="Simulated Terminal Spot Distribution">
                <div className="h-64 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={result.terminal_spot_histogram}>
                      <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                      <XAxis dataKey="bin_center" stroke="#8B95A5" tick={{ fontSize: 10 }} tickFormatter={(v: number) => v.toFixed(0)} />
                      <YAxis stroke="#8B95A5" tick={{ fontSize: 10 }} />
                      <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                      <Bar dataKey="count" name="Paths" fill="#38BDF8" isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Panel>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
