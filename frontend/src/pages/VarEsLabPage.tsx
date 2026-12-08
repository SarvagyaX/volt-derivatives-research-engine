import { useEffect, useState } from 'react';
import { Download, FlaskConical, Play } from 'lucide-react';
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
import { formatCurrency, formatNumber, formatPct } from '@/lib/utils';
import { phase2Api } from '@/services/phase2Api';
import { phase3Api } from '@/services/phase3Api';
import type { DatasetMetadata } from '@/types/api';
import type { PortfolioPosition, PortfolioVarResponse } from '@/types/phase2';
import type { BacktestMethod, RollingBacktestResponse } from '@/types/phase3';

const DEFAULT_VAR_POSITIONS: PortfolioPosition[] = [
  {
    position_id: 'OPT-1',
    underlying: 'EQ_A',
    instrument_type: 'call',
    side: 'long',
    quantity: 2,
    multiplier: 100,
    spot: 100,
    strike: 100,
    time_to_maturity: 0.5,
    volatility: 0.25,
    rate: 0.05,
    dividend_yield: 0.01,
    entry_price: null,
  },
  {
    position_id: 'STK-1',
    underlying: 'EQ_A',
    instrument_type: 'stock',
    side: 'long',
    quantity: 100,
    multiplier: 1,
    spot: 100,
    strike: null,
    time_to_maturity: 0,
    volatility: 0.25,
    rate: 0.05,
    dividend_yield: 0.01,
    entry_price: null,
  },
];

export function VarEsLabPage() {
  const [confidenceStr, setConfidenceStr] = useState<'0.95' | '0.99'>('0.95');
  const [horizonDays, setHorizonDays] = useState(1);
  const [simulations, setSimulations] = useState(10_000);
  const [seed, setSeed] = useState(42);
  const [datasets, setDatasets] = useState<DatasetMetadata[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<string>('none');

  const [result, setResult] = useState<PortfolioVarResponse | null>(null);
  const [btMethod, setBtMethod] = useState<BacktestMethod>('historical');
  const [lookbackWindow, setLookbackWindow] = useState(60);
  const [backtestResult, setBacktestResult] = useState<RollingBacktestResponse | null>(null);
  const [btLoading, setBtLoading] = useState(false);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const runRollingBacktest = async (dsOverride?: string) => {
    setBtLoading(true);
    setError(null);
    const dsChoice = dsOverride ?? selectedDatasetId;
    try {
      // If no historical CSV is chosen, build deterministic regime-switching synthetic returns for demo
      const syntheticReturns = Array.from({ length: 180 }, (_, i) => {
        const vol = i >= 100 && i <= 125 ? 0.028 : 0.013;
        return vol * Math.sin(i * 1.7 + seed) * 1.15 - 0.0002;
      });
      const res = await phase3Api.runRollingVarBacktest({
        positions: DEFAULT_VAR_POSITIONS,
        ...(dsChoice !== 'none'
          ? { dataset_id: Number(dsChoice) }
          : { log_returns: syntheticReturns }),
        confidence_level: Number(confidenceStr),
        lookback_window: lookbackWindow,
        method: btMethod,
        mc_simulations: Math.min(simulations, 5000),
        seed,
      });
      setBacktestResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Rolling VaR backtest failed.');
    } finally {
      setBtLoading(false);
    }
  };

  const exportBacktestCsv = () => {
    if (!backtestResult) return;
    const header = 'index,date,realized_return,realized_loss,predicted_var,predicted_es,is_exception,rolling_exception_rate\n';
    const lines = backtestResult.timeline
      .map(
        (pt) =>
          `${pt.index},${pt.date},${pt.realized_return},${pt.realized_loss},${pt.predicted_var},${pt.predicted_es},${pt.is_exception},${pt.rolling_exception_rate}`,
      )
      .join('\n');
    const blob = new Blob([header + lines], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `volt_rolling_backtest_${backtestResult.method}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const runVar = async (dsOverride?: string) => {
    setLoading(true);
    setError(null);
    setNotice(null);
    const dsChoice = dsOverride ?? selectedDatasetId;
    try {
      const res = await phase2Api.computeVarEs({
        positions: DEFAULT_VAR_POSITIONS,
        confidence_level: Number(confidenceStr),
        horizon_days: horizonDays,
        simulations,
        seed,
        ...(dsChoice !== 'none' ? { dataset_id: Number(dsChoice) } : {}),
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'VaR calculation failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const init = async () => {
      try {
        const list = await phase2Api.listDatasetsByType('historical_prices');
        setDatasets(list);
      } catch {
        // ignore
      }
      await runVar('none');
    };
    void init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveExperiment = async () => {
    if (!result) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `VaR/ES ${formatPct(result.confidence_level, 0)} (${result.horizon_days}d)`,
        category: 'var_es',
        model: 'Historical + Parametric + Monte Carlo VaR/ES',
        parameters: { confidence_level: result.confidence_level, horizon_days: result.horizon_days, simulations: result.simulations },
        results: {
          parametric_var: result.parametric.var,
          parametric_es: result.parametric.expected_shortfall,
          mc_var: result.monte_carlo.var,
          mc_es: result.monte_carlo.expected_shortfall,
          historical_var: result.historical?.var ?? null,
        },
        dataset_id: selectedDatasetId !== 'none' ? Number(selectedDatasetId) : null,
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
        title="VaR & Expected Shortfall Settings"
        subtitle="Loss-positive convention (L = -ΔV); Historical, Parametric & MC full repricing"
        className="xl:col-span-4"
      >
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void runVar();
          }}
          className="space-y-3"
        >
          <SegmentedControl<'0.95' | '0.99'>
            label="Confidence Level"
            value={confidenceStr}
            onChange={setConfidenceStr}
            options={[
              { value: '0.95', label: '95% VaR / ES' },
              { value: '0.99', label: '99% VaR / ES' },
            ]}
          />

          <div className="grid grid-cols-2 gap-2.5">
            <NumberField label="Risk Horizon" unit="days" step="1" min="1" max="252" value={horizonDays} onChange={(e) => setHorizonDays(Math.round(Number(e.target.value)))} />
            <NumberField label="MC Simulations" step="1" min="500" max="100000" value={simulations} onChange={(e) => setSimulations(Math.round(Number(e.target.value)))} />
          </div>
          <NumberField label="Random Seed" step="1" min="0" value={seed} onChange={(e) => setSeed(Math.round(Number(e.target.value)))} />

          <div className="space-y-1">
            <label htmlFor="var-dataset" className="text-[11px] font-medium text-volt-muted">
              Historical Price Dataset (for Historical VaR &amp; Backtest)
            </label>
            <select
              id="var-dataset"
              value={selectedDatasetId}
              onChange={(e) => {
                setSelectedDatasetId(e.target.value);
                void runVar(e.target.value);
              }}
              className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2 text-xs text-volt-text outline-none focus:border-volt-accent"
            >
              <option value="none">None (Parametric &amp; MC Only)</option>
              {datasets.map((d) => (
                <option key={d.id} value={String(d.id)}>
                  {d.name} ({d.is_synthetic ? 'SYNTHETIC' : 'USER CSV'})
                </option>
              ))}
            </select>
          </div>

          <Button type="submit" className="w-full" disabled={loading}>
            {loading ? 'Estimating Tail Risk...' : 'Compute VaR & Expected Shortfall'}
          </Button>
        </form>
      </Panel>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Risk Calculation Error" message={error} />}
        {notice && <AlertBanner variant="info" title="Saved" message={notice} />}

        {result && (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetricTile label="Portfolio Value" value={formatCurrency(result.portfolio_value)} sublabel={`${result.horizon_days}d @ ${formatPct(result.confidence_level, 0)}`} />
              <MetricTile label="Monte Carlo VaR" value={formatCurrency(result.monte_carlo.var)} sublabel={`ES: ${formatCurrency(result.monte_carlo.expected_shortfall)}`} tone="warning" />
              <MetricTile label="Parametric VaR" value={formatCurrency(result.parametric.var)} sublabel={`ES: ${formatCurrency(result.parametric.expected_shortfall)}`} tone="accent" />
              <MetricTile
                label="Historical VaR"
                value={result.historical ? formatCurrency(result.historical.var) : 'No Dataset'}
                sublabel={result.historical ? `ES: ${formatCurrency(result.historical.expected_shortfall)}` : 'Select dataset in Volatility Lab'}
                tone={result.historical ? 'negative' : 'default'}
              />
            </div>

            <Panel
              title="Simulated Portfolio Loss Distribution (Positive = Loss)"
              actions={
                <Button size="sm" variant="secondary" onClick={() => void saveExperiment()}>
                  <FlaskConical className="h-3.5 w-3.5" /> Save Experiment
                </Button>
              }
            >
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={result.loss_histogram}>
                    <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                    <XAxis dataKey="loss_center" stroke="#8B95A5" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `$${v.toFixed(0)}`} />
                    <YAxis stroke="#8B95A5" tick={{ fontSize: 10 }} />
                    <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                    <ReferenceLine x={0} stroke="#475569" strokeDasharray="3 3" />
                    <Bar dataKey="count" name="Scenarios" fill="#F43F5E" isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Panel>

            {result.backtest && (
              <Panel
                title="Historical VaR Coverage Backtest"
                actions={<Badge variant={result.backtest.coverage_status === 'within_expected_band' ? 'success' : 'warning'}>{result.backtest.coverage_status}</Badge>}
              >
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <MetricTile label="Observations" value={String(result.backtest.observations_tested)} />
                  <MetricTile label="Exceedances" value={String(result.backtest.exceedance_count)} />
                  <MetricTile label="Observed Rate" value={formatPct(result.backtest.exceedance_rate, 2)} />
                  <MetricTile label="Expected Rate" value={formatPct(result.backtest.expected_rate, 2)} />
                </div>
                <p className="mt-2.5 text-[11px] text-volt-muted">{result.backtest.caveat}</p>
              </Panel>
            )}

            <Panel
              title="Look-Ahead-Free Rolling VaR & ES Backtesting"
              subtitle="Uses strictly past window [t - W, t - 1] with Kupiec POF, Christoffersen Markov Independence & Acerbi ES Z2"
              actions={
                <div className="flex flex-wrap gap-2">
                  {backtestResult && (
                    <Button size="sm" variant="secondary" onClick={exportBacktestCsv}>
                      <Download className="h-3.5 w-3.5" /> Export CSV
                    </Button>
                  )}
                  <Button size="sm" variant="primary" disabled={btLoading} onClick={() => void runRollingBacktest()}>
                    <Play className="h-3.5 w-3.5" /> {btLoading ? 'Backtesting...' : 'Run Rolling Backtest'}
                  </Button>
                </div>
              }
            >
              <div className="mb-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
                <SegmentedControl<BacktestMethod>
                  label="Rolling Model"
                  value={btMethod}
                  onChange={setBtMethod}
                  options={[
                    { value: 'historical', label: 'Historical' },
                    { value: 'parametric', label: 'Parametric' },
                    { value: 'monte_carlo', label: 'Monte Carlo' },
                  ]}
                />
                <NumberField
                  label="Lookback Window (W)"
                  unit="days"
                  min="20"
                  max="500"
                  step="5"
                  value={lookbackWindow}
                  onChange={(e) => setLookbackWindow(Math.round(Number(e.target.value)))}
                />
                <div className="flex items-end pb-1 text-[11px] text-volt-muted">
                  {selectedDatasetId === 'none'
                    ? 'Using 180-day synthetic regime demo (select a dataset on left for uploaded CSV).'
                    : `Backtesting against Historical Dataset #${selectedDatasetId}.`}
                </div>
              </div>

              {backtestResult && (
                <div className="space-y-3">
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <MetricTile
                      label="Kupiec POF (LR_uc)"
                      value={`${formatNumber(backtestResult.kupiec.lr_uc, 3)} (p=${formatNumber(backtestResult.kupiec.p_value, 3)})`}
                      sublabel={`${backtestResult.kupiec.exceptions}/${backtestResult.kupiec.observations} breaches (${formatPct(backtestResult.kupiec.observed_rate, 2)})`}
                      tone={backtestResult.kupiec.reject_at_5pct ? 'negative' : 'positive'}
                    />
                    <MetricTile
                      label="Christoffersen Ind."
                      value={`${formatNumber(backtestResult.christoffersen.lr_ind, 3)} (p=${formatNumber(backtestResult.christoffersen.p_value_ind, 3)})`}
                      sublabel={`π0=${formatPct(backtestResult.christoffersen.pi0, 2)} vs π1=${formatPct(backtestResult.christoffersen.pi1, 2)}`}
                      tone={backtestResult.christoffersen.reject_ind_at_5pct ? 'warning' : 'positive'}
                    />
                    <MetricTile
                      label="Conditional Cov. (CC)"
                      value={`${formatNumber(backtestResult.christoffersen.lr_cc, 3)} (p=${formatNumber(backtestResult.christoffersen.p_value_cc, 3)})`}
                      sublabel={backtestResult.christoffersen.reject_cc_at_5pct ? 'Rejected at 5%' : 'Accepted at 5%'}
                      tone={backtestResult.christoffersen.reject_cc_at_5pct ? 'negative' : 'positive'}
                    />
                    <MetricTile
                      label="ES Tail Ratio & Z2"
                      value={
                        backtestResult.es_diagnostics.realized_to_predicted_es_ratio != null
                          ? `${formatNumber(backtestResult.es_diagnostics.realized_to_predicted_es_ratio, 3)}x`
                          : 'N/A'
                      }
                      sublabel={
                        backtestResult.es_diagnostics.acerbi_z2_statistic != null
                          ? `Acerbi Z2: ${formatNumber(backtestResult.es_diagnostics.acerbi_z2_statistic, 3)}`
                          : 'No exceptions'
                      }
                      tone="accent"
                    />
                  </div>

                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={backtestResult.timeline.map((pt) => ({
                          date: pt.date,
                          realizedLoss: Number(pt.realized_loss.toFixed(2)),
                          predictedVar: Number(pt.predicted_var.toFixed(2)),
                          predictedEs: Number(pt.predicted_es.toFixed(2)),
                        }))}
                      >
                        <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                        <XAxis dataKey="date" stroke="#8B95A5" tick={{ fontSize: 10 }} minTickGap={20} />
                        <YAxis stroke="#8B95A5" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `$${v.toFixed(0)}`} />
                        <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '11px' }} />
                        <Legend wrapperStyle={{ fontSize: '11px' }} />
                        <Line type="monotone" dataKey="realizedLoss" name="Realized 1D Loss ($)" stroke="#38BDF8" dot={false} strokeWidth={1.5} isAnimationActive={false} />
                        <Line type="monotone" dataKey="predictedVar" name="Rolling Predicted VaR ($)" stroke="#F59E0B" dot={false} strokeWidth={1.8} isAnimationActive={false} />
                        <Line type="monotone" dataKey="predictedEs" name="Rolling Predicted ES ($)" stroke="#F43F5E" strokeDasharray="4 4" dot={false} strokeWidth={1.5} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>

                  <div className="space-y-1 rounded border border-volt-border bg-volt-bg p-2.5 text-[11px] text-volt-muted">
                    <div><strong className="text-volt-text">Kupiec POF:</strong> {backtestResult.kupiec.interpretation}</div>
                    <div><strong className="text-volt-text">Christoffersen:</strong> {backtestResult.christoffersen.interpretation}</div>
                    <div><strong className="text-volt-text">ES Tail:</strong> {backtestResult.es_diagnostics.interpretation}</div>
                  </div>
                </div>
              )}
            </Panel>

            <Panel title="Risk Model Assumptions & Sign Conventions">
              <ul className="space-y-1 text-xs text-volt-muted">
                {result.methodology_notes.map((n) => (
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
