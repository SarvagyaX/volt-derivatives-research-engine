import { useEffect, useState } from 'react';
import { FlaskConical } from 'lucide-react';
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
import { phase2Api } from '@/services/phase2Api';
import type { ExerciseStyle, OptionContractParams, OptionType } from '@/types/api';
import type { CrankNicolsonResponse } from '@/types/phase2';

interface PdePricingLabPageProps {
  contract: OptionContractParams;
  onChangeContract: (next: OptionContractParams) => void;
}

export function PdePricingLabPage({ contract, onChangeContract }: PdePricingLabPageProps) {
  const [exerciseStyle, setExerciseStyle] = useState<ExerciseStyle>('european');
  const [spotSteps, setSpotSteps] = useState(160);
  const [timeSteps, setTimeSteps] = useState(160);
  const [sMaxMult, setSMaxMult] = useState(3.5);

  const [result, setResult] = useState<CrankNicolsonResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const updateField = <K extends keyof OptionContractParams>(key: K, val: OptionContractParams[K]) => {
    onChangeContract({ ...contract, [key]: val });
  };

  const runPde = async () => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase2Api.priceCrankNicolsonPde({
        ...contract,
        exercise_style: exerciseStyle,
        spot_steps: spotSteps,
        time_steps: timeSteps,
        s_max_multiplier: sMaxMult,
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Crank-Nicolson PDE solve failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runPde();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveExperiment = async () => {
    if (!result) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `CN-PDE ${result.exercise_style.toUpperCase()} ${result.option_type.toUpperCase()}`,
        category: 'pde_pricing',
        model: 'Crank-Nicolson + Rannacher + PSOR',
        parameters: { ...contract, exercise_style: result.exercise_style, spot_steps: result.spot_steps, time_steps: result.time_steps },
        results: {
          pde_price: result.price,
          bsm_european: result.bsm_european_benchmark,
          crr_benchmark: result.crr_benchmark,
          error_vs_crr: result.error_vs_crr,
        },
        diagnostics: { grid_peclet_max: result.grid_peclet_max },
      });
      setNotice(`Saved Experiment #${saved.id}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save experiment.');
    }
  };

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <Panel
        title="Crank-Nicolson PDE Parameters"
        subtitle="Rannacher-smoothed finite differences + PSOR free-boundary constraint"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void runPde();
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
          <SegmentedControl<ExerciseStyle>
            label="Exercise Style"
            value={exerciseStyle}
            onChange={setExerciseStyle}
            options={[
              { value: 'european', label: 'European' },
              { value: 'american', label: 'American (PSOR)' },
            ]}
          />
          <div className="grid grid-cols-2 gap-2.5">
            <NumberField label="Spot (S)" unit="$" value={contract.spot} onChange={(e) => updateField('spot', Number(e.target.value))} />
            <NumberField label="Strike (K)" unit="$" value={contract.strike} onChange={(e) => updateField('strike', Number(e.target.value))} />
            <NumberField label="Maturity (T)" unit="yr" value={contract.time_to_maturity} onChange={(e) => updateField('time_to_maturity', Number(e.target.value))} />
            <NumberField label="Volatility (σ)" unit="dec" value={contract.volatility} onChange={(e) => updateField('volatility', Number(e.target.value))} />
            <NumberField label="Rate (r)" unit="dec" value={contract.rate} onChange={(e) => updateField('rate', Number(e.target.value))} />
            <NumberField label="Div Yield (q)" unit="dec" value={contract.dividend_yield} onChange={(e) => updateField('dividend_yield', Number(e.target.value))} />
            <NumberField label="Spot Grid (M)" step="1" min="20" max="600" value={spotSteps} onChange={(e) => setSpotSteps(Math.round(Number(e.target.value)))} />
            <NumberField label="Time Grid (N)" step="1" min="10" max="1000" value={timeSteps} onChange={(e) => setTimeSteps(Math.round(Number(e.target.value)))} />
          </div>
          <NumberField label="S_max Multiplier" min="2" max="8" value={sMaxMult} onChange={(e) => setSMaxMult(Number(e.target.value))} />
          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Solving Tridiagonal PDE...' : 'Solve Crank-Nicolson PDE'}
          </Button>
        </form>
      </Panel>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="PDE Error" message={error} />}
        {notice && <AlertBanner variant="info" title="Saved" message={notice} />}

        {result && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetricTile label="PDE Option Price" value={formatNumber(result.price, 4)} sublabel={`Grid ${result.spot_steps}×${result.time_steps}`} tone="accent" />
              <MetricTile label="CRR Benchmark" value={formatNumber(result.crr_benchmark, 4)} sublabel={`Err: ${result.error_vs_crr >= 0 ? '+' : ''}${formatNumber(result.error_vs_crr, 5)}`} />
              <MetricTile label="BSM European" value={formatNumber(result.bsm_european_benchmark, 4)} sublabel={result.error_vs_bsm !== null ? `Err: ${formatNumber(result.error_vs_bsm, 5)}` : 'American Exercise'} />
              <MetricTile label="Grid Spacing (ΔS / Δt)" value={`${result.ds.toFixed(2)}`} sublabel={`Δt=${result.dt.toFixed(4)}y | Pe=${result.grid_peclet_max.toFixed(2)}`} />
            </div>

            <Panel
              title="PDE Option Value vs Intrinsic Payoff Profile"
              actions={
                <div className="flex items-center gap-2">
                  <Badge variant="success">Rannacher Smooth</Badge>
                  <Button size="sm" variant="secondary" onClick={() => void saveExperiment()}>
                    <FlaskConical className="h-3.5 w-3.5" /> Save Experiment
                  </Button>
                </div>
              }
            >
              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={result.value_profile}>
                    <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                    <XAxis dataKey="spot" stroke="#8B95A5" tick={{ fontSize: 11 }} tickFormatter={(v: number) => `$${v.toFixed(0)}`} />
                    <YAxis stroke="#8B95A5" tick={{ fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                    <Legend wrapperStyle={{ fontSize: '12px' }} />
                    <Line type="linear" dataKey="option_value" name="PDE Value V(S,0)" stroke="#38BDF8" strokeWidth={2} dot={false} isAnimationActive={false} />
                    <Line type="linear" dataKey="intrinsic_value" name="Intrinsic Payoff" stroke="#94A3B8" strokeDasharray="4 4" dot={false} isAnimationActive={false} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            </Panel>

            <Panel title="Grid Refinement Convergence & Boundary Assumptions">
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs tabular-nums">
                  <thead>
                    <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                      <th className="py-2 pr-3">Grid (M × N)</th>
                      <th className="py-2 pr-3">PDE Price</th>
                      <th className="py-2 pr-3">Error vs BSM</th>
                      <th className="py-2 text-right">Error vs CRR</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-volt-border/50">
                    {result.convergence_series.map((pt) => (
                      <tr key={`${pt.spot_steps}-${pt.time_steps}`}>
                        <td className="py-1.5 pr-3">{pt.spot_steps} × {pt.time_steps}</td>
                        <td className="py-1.5 pr-3 text-volt-accent">{pt.pde_price.toFixed(5)}</td>
                        <td className="py-1.5 pr-3">{pt.error_vs_bsm !== null ? pt.error_vs_bsm.toFixed(5) : 'N/A (Amer)'}</td>
                        <td className="py-1.5 text-right">{pt.error_vs_crr.toFixed(5)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <ul className="mt-3 space-y-1 border-t border-volt-border/70 pt-2.5 text-[11px] text-volt-muted">
                {result.boundary_assumptions.concat(result.notes).map((m) => (
                  <li key={m}>• {m}</li>
                ))}
              </ul>
            </Panel>
          </>
        )}
      </div>
    </div>
  );
}
