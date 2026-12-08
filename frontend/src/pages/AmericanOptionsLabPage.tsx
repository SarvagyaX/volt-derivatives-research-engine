import { useEffect, useState } from 'react';
import { FlaskConical } from 'lucide-react';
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
import { Button } from '@/components/ui/Button';
import { MetricTile } from '@/components/ui/MetricTile';
import { NumberField } from '@/components/ui/NumberField';
import { Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { formatNumber, formatPct } from '@/lib/utils';
import { phase2Api } from '@/services/phase2Api';
import type { OptionContractParams, OptionType } from '@/types/api';
import type { LongstaffSchwartzResponse } from '@/types/phase2';

interface AmericanOptionsLabPageProps {
  contract: OptionContractParams;
  onChangeContract: (next: OptionContractParams) => void;
}

export function AmericanOptionsLabPage({
  contract,
  onChangeContract,
}: AmericanOptionsLabPageProps) {
  const [paths, setPaths] = useState(20_000);
  const [steps, setSteps] = useState(50);
  const [basis, setBasis] = useState<'laguerre' | 'polynomial'>('laguerre');
  const [degree, setDegree] = useState(3);
  const [seed, setSeed] = useState(42);

  const [result, setResult] = useState<LongstaffSchwartzResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const updateField = <K extends keyof OptionContractParams>(key: K, val: OptionContractParams[K]) => {
    onChangeContract({ ...contract, [key]: val });
  };

  const runLsmc = async () => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase2Api.priceLongstaffSchwartz({
        ...contract,
        paths,
        steps,
        basis,
        degree,
        antithetic: true,
        seed,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Longstaff-Schwartz calculation failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runLsmc();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveExperiment = async () => {
    if (!result) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `LSMC American ${result.option_type.toUpperCase()} (${result.basis})`,
        category: 'lsmc_american',
        model: `Longstaff-Schwartz (${result.basis} deg=${result.degree})`,
        parameters: { ...contract, paths: result.paths, steps: result.steps, basis: result.basis, degree: result.degree },
        results: {
          lsmc_price: result.price,
          standard_error: result.standard_error,
          crr_american_benchmark: result.crr_american_benchmark,
          bsm_european_benchmark: result.bsm_european_benchmark,
        },
        seed: result.seed,
      });
      setNotice(`Saved Experiment #${saved.id}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save experiment.');
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <Panel
        title="Longstaff-Schwartz (LSMC) Inputs"
        subtitle="Least-squares backward continuation regression for American exercise"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void runLsmc();
          }}
          className="space-y-3"
        >
          <SegmentedControl<OptionType>
            label="Option Type"
            value={contract.option_type}
            onChange={(val) => updateField('option_type', val)}
            options={[
              { value: 'put', label: 'American Put' },
              { value: 'call', label: 'American Call' },
            ]}
          />
          <SegmentedControl<'laguerre' | 'polynomial'>
            label="Regression Basis"
            value={basis}
            onChange={setBasis}
            options={[
              { value: 'laguerre', label: 'Laguerre' },
              { value: 'polynomial', label: 'Polynomial' },
            ]}
          />
          <div className="grid grid-cols-2 gap-2.5">
            <NumberField label="Spot (S)" unit="$" value={contract.spot} onChange={(e) => updateField('spot', Number(e.target.value))} />
            <NumberField label="Strike (K)" unit="$" value={contract.strike} onChange={(e) => updateField('strike', Number(e.target.value))} />
            <NumberField label="Maturity (T)" unit="yr" value={contract.time_to_maturity} onChange={(e) => updateField('time_to_maturity', Number(e.target.value))} />
            <NumberField label="Volatility (σ)" unit="dec" value={contract.volatility} onChange={(e) => updateField('volatility', Number(e.target.value))} />
            <NumberField label="Rate (r)" unit="dec" value={contract.rate} onChange={(e) => updateField('rate', Number(e.target.value))} />
            <NumberField label="Div Yield (q)" unit="dec" value={contract.dividend_yield} onChange={(e) => updateField('dividend_yield', Number(e.target.value))} />
            <NumberField label="Paths" step="1" min="200" max="100000" value={paths} onChange={(e) => setPaths(Math.round(Number(e.target.value)))} />
            <NumberField label="Exercise Dates" step="1" min="5" max="250" value={steps} onChange={(e) => setSteps(Math.round(Number(e.target.value)))} />
            <NumberField label="Basis Degree" step="1" min="2" max="4" value={degree} onChange={(e) => setDegree(Math.round(Number(e.target.value)))} />
            <NumberField label="Seed" step="1" min="0" value={seed} onChange={(e) => setSeed(Math.round(Number(e.target.value)))} />
          </div>
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Running Backward Regression...' : 'Run Longstaff-Schwartz'}
          </Button>
        </form>
      </Panel>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="LSMC Error" message={error} />}
        {notice && <AlertBanner variant="info" title="Saved" message={notice} />}

        {result && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetricTile
                label="LSMC American Price"
                value={formatNumber(result.price, 4)}
                sublabel={`SE: ±${formatNumber(result.standard_error, 4)}`}
                tone="accent"
              />
              <MetricTile
                label="CRR American Benchmark"
                value={formatNumber(result.crr_american_benchmark, 4)}
                sublabel={`Diff: ${result.diff_vs_crr_american >= 0 ? '+' : ''}${formatNumber(result.diff_vs_crr_american, 4)}`}
              />
              <MetricTile
                label="BSM European Benchmark"
                value={formatNumber(result.bsm_european_benchmark, 4)}
                sublabel={`Early Prem: ${result.early_exercise_premium_vs_bsm >= 0 ? '+' : ''}${formatNumber(result.early_exercise_premium_vs_bsm, 4)}`}
                tone="positive"
              />
              <MetricTile
                label="Early Exercise Rate"
                value={formatPct(result.early_exercise_path_fraction, 1)}
                sublabel={result.exercised_at_t0 ? 'Immediate t=0 optimal' : `95% CI [${result.ci_95_low.toFixed(2)}, ${result.ci_95_high.toFixed(2)}]`}
              />
            </div>

            <Panel
              title="LSMC Path-Count Convergence vs CRR American"
              actions={
                <Button size="sm" variant="secondary" onClick={() => void saveExperiment()}>
                  <FlaskConical className="h-3.5 w-3.5" /> Save Experiment
                </Button>
              }
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={result.convergence_series}>
                    <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                    <XAxis dataKey="paths" stroke="#8B95A5" tick={{ fontSize: 11 }} />
                    <YAxis
                      stroke="#8B95A5"
                      tick={{ fontSize: 11 }}
                      tickFormatter={(v: number) => v.toFixed(2)}
                      domain={[
                        (dataMin: number) =>
                          Number((Math.min(dataMin, result.crr_american_benchmark) - 0.05).toFixed(2)),
                        (dataMax: number) =>
                          Number((Math.max(dataMax, result.crr_american_benchmark) + 0.05).toFixed(2)),
                      ]}
                    />
                    <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <ReferenceLine y={result.crr_american_benchmark} stroke="#10B981" strokeDasharray="4 4" label={{ value: `CRR=${result.crr_american_benchmark.toFixed(3)}`, fill: '#10B981', fontSize: 11, position: 'insideTopLeft' }} />
                    <ReferenceLine y={result.bsm_european_benchmark} stroke="#8B95A5" strokeDasharray="2 4" />
                    <Line type="monotone" dataKey="lsmc_price" name="LSMC Price" stroke="#38BDF8" strokeWidth={2} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
              <ul className="mt-3 space-y-1 border-t border-volt-border/70 pt-2.5 text-[11px] text-volt-muted">
                {result.notes.map((n) => (
                  <li key={n}>• {n}</li>
                ))}
              </ul>
            </Panel>
          </>
        )}
      </div>
    </div>
  );
}
