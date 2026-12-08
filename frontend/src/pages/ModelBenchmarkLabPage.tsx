import { useEffect, useState } from 'react';
import { FlaskConical, Play } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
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
import { formatCurrency, formatNumber } from '@/lib/utils';
import { phase2Api } from '@/services/phase2Api';
import { phase3Api } from '@/services/phase3Api';
import type { OptionType } from '@/types/api';
import type { CrossModelBenchmarkResponse } from '@/types/phase3';

export function ModelBenchmarkLabPage() {
  const [spot, setSpot] = useState(100);
  const [strike, setStrike] = useState(105);
  const [maturity, setMaturity] = useState(0.75);
  const [rate, setRate] = useState(0.04);
  const [divYield, setDivYield] = useState(0.015);
  const [volatility, setVolatility] = useState(0.25);
  const [optionType, setOptionType] = useState<OptionType>('put');
  const [crrSteps, setCrrSteps] = useState(300);
  const [mcPaths, setMcPaths] = useState(15_000);
  const [pdeSteps, setPdeSteps] = useState(120);
  const [hestonXi, setHestonXi] = useState(0.35);
  const [hestonRho, setHestonRho] = useState(-0.6);
  const [seed, setSeed] = useState(42);

  const [result, setResult] = useState<CrossModelBenchmarkResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const runBenchmark = async () => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase3Api.runCrossModelBenchmark({
        spot,
        strike,
        time_to_maturity: maturity,
        rate,
        dividend_yield: divYield,
        volatility,
        option_type: optionType,
        crr_steps: crrSteps,
        mc_paths: mcPaths,
        mc_steps: 40,
        pde_spot_steps: pdeSteps,
        pde_time_steps: pdeSteps,
        heston_kappa: 2.0,
        heston_xi: hestonXi,
        heston_rho: hestonRho,
        seed,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Cross-model benchmark failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runBenchmark();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveExperiment = async () => {
    if (!result) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `Benchmark ${optionType.toUpperCase()} (S=${spot}, K=${strike})`,
        category: 'cross_benchmark',
        model: '9-Model Cross-Validation Suite',
        parameters: {
          spot,
          strike,
          time_to_maturity: maturity,
          rate,
          dividend_yield: divYield,
          volatility,
          option_type: optionType,
        },
        results: {
          bsm_european: result.bsm_european_price,
          crr_american: result.crr_american_price,
          heston_cf: result.heston_cf_price,
        },
        seed,
        runtime_ms: result.rows.reduce((acc, r) => acc + r.runtime_ms, 0),
      });
      setNotice(`Saved Experiment #${saved.id}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save benchmark experiment.');
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <Panel
        title="Cross-Model Benchmark Controls"
        subtitle="Compare BSM, CRR Lattice, MC CV, LSMC, Crank-Nicolson PDE & Heston SV"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void runBenchmark();
          }}
          className="space-y-3"
        >
          <SegmentedControl<OptionType>
            label="Option Type"
            value={optionType}
            onChange={setOptionType}
            options={[
              { value: 'put', label: 'Put Option' },
              { value: 'call', label: 'Call Option' },
            ]}
          />

          <div className="grid grid-cols-2 gap-2.5">
            <NumberField label="Spot (S)" unit="$" min="0.01" value={spot} onChange={(e) => setSpot(Number(e.target.value))} />
            <NumberField label="Strike (K)" unit="$" min="0.01" value={strike} onChange={(e) => setStrike(Number(e.target.value))} />
            <NumberField label="Maturity (T)" unit="yr" step="0.05" min="0.01" value={maturity} onChange={(e) => setMaturity(Number(e.target.value))} />
            <NumberField label="Volatility (σ)" unit="dec" step="0.01" min="0.01" value={volatility} onChange={(e) => setVolatility(Number(e.target.value))} />
            <NumberField label="Rate (r)" unit="dec" step="0.005" value={rate} onChange={(e) => setRate(Number(e.target.value))} />
            <NumberField label="Div Yield (q)" unit="dec" step="0.005" value={divYield} onChange={(e) => setDivYield(Number(e.target.value))} />
            <NumberField label="CRR Steps" step="50" min="25" max="2000" value={crrSteps} onChange={(e) => setCrrSteps(Math.round(Number(e.target.value)))} />
            <NumberField label="PDE Grid (N)" step="20" min="40" max="400" value={pdeSteps} onChange={(e) => setPdeSteps(Math.round(Number(e.target.value)))} />
            <NumberField label="MC Paths" step="1000" min="500" max="100000" value={mcPaths} onChange={(e) => setMcPaths(Math.round(Number(e.target.value)))} />
            <NumberField label="Heston Vol-of-Var (ξ)" step="0.05" min="0.01" value={hestonXi} onChange={(e) => setHestonXi(Number(e.target.value))} />
            <NumberField label="Heston Corr (ρ)" step="0.05" min="-0.95" max="0.95" value={hestonRho} onChange={(e) => setHestonRho(Number(e.target.value))} />
            <NumberField label="Seed" step="1" min="0" value={seed} onChange={(e) => setSeed(Math.round(Number(e.target.value)))} />
          </div>

          <Button type="submit" className="w-full" disabled={loading}>
            <Play className="h-3.5 w-3.5" />
            {loading ? 'Running 9-Model Benchmark...' : 'Run Cross-Model Benchmark'}
          </Button>
        </form>
      </Panel>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Benchmark Error" message={error} />}
        {notice && <AlertBanner variant="info" title="Saved" message={notice} />}

        {result && (
          <>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <MetricTile label="BSM European Ref" value={formatCurrency(result.bsm_european_price, 4)} sublabel="Closed-form constant vol" tone="accent" />
              <MetricTile label="CRR American Ref" value={formatCurrency(result.crr_american_price, 4)} sublabel="Early-exercise lattice benchmark" tone="positive" />
              <MetricTile label="Heston CF Stochastic" value={formatCurrency(result.heston_cf_price, 4)} sublabel={`Stoch-vol regime (ξ=${hestonXi})`} tone="warning" />
            </div>

            <Panel
              title="Measured Runtime & Cross-Model Numerical Accuracy"
              subtitle="CPU timings measured in-process per engine; European, American & Stochastic-Vol regimes separated"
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
                      <th className="py-2 pr-2">Model</th>
                      <th className="py-2 pr-2">Regime / Style</th>
                      <th className="py-2 pr-2">Price</th>
                      <th className="py-2 pr-2">Diff vs Ref</th>
                      <th className="py-2 pr-2">Runtime</th>
                      <th className="py-2 text-right">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-volt-border/50">
                    {result.rows.map((row) => (
                      <tr key={row.model_id} className="hover:bg-volt-elevated/40">
                        <td className="py-1.5 pr-2 font-sans font-medium text-volt-text">{row.model_name}</td>
                        <td className="py-1.5 pr-2 font-sans text-[11px] text-volt-muted">
                          {row.regime} ({row.exercise_style})
                        </td>
                        <td className="py-1.5 pr-2 text-volt-accent">{formatCurrency(row.price, 4)}</td>
                        <td className="py-1.5 pr-2">
                          {row.abs_diff_vs_reference >= 0 ? '+' : ''}
                          {formatNumber(row.abs_diff_vs_reference, 5)}
                        </td>
                        <td className="py-1.5 pr-2 text-slate-300">{row.runtime_ms.toFixed(2)} ms</td>
                        <td className="py-1.5 text-right">
                          <Badge variant={row.convergence_status.includes('converged') || row.convergence_status === 'exact_closed_form' || row.convergence_status === 'stochastic_vol_regime' ? 'success' : 'warning'}>
                            {row.convergence_status}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>

            <Panel title="Solver Runtime Comparison (ms)">
              <div className="h-56 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={result.rows.map((r) => ({
                      model: r.model_id
                        .replace('_european', ' EU')
                        .replace('_american', ' AM')
                        .replace('_control_variate', ' CV')
                        .replace('_lsmc', 'LSMC')
                        .replace('_', ' ')
                        .toUpperCase(),
                      runtime_ms: Number(r.runtime_ms.toFixed(2)),
                    }))}
                  >
                    <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                    <XAxis dataKey="model" stroke="#8B95A5" interval={0} tick={{ fontSize: 10 }} />
                    <YAxis stroke="#8B95A5" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${v}ms`} />
                    <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '11px' }} />
                    <Bar dataKey="runtime_ms" name="Runtime (ms)" fill="#38BDF8" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>
          </>
        )}
      </div>
    </div>
  );
}
