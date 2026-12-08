import { useEffect, useState } from 'react';
import { FlaskConical, Plus, Trash2 } from 'lucide-react';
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
import { RiskStressHeatmap } from '@/components/charts/RiskStressHeatmap';
import { AlertBanner } from '@/components/ui/AlertBanner';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { MetricTile } from '@/components/ui/MetricTile';
import { NumberField } from '@/components/ui/NumberField';
import { Panel } from '@/components/ui/Panel';
import { formatCurrency, formatNumber } from '@/lib/utils';
import { phase2Api } from '@/services/phase2Api';
import type { PortfolioAnalyzeResponse, PortfolioPosition } from '@/types/phase2';

const DEFAULT_POSITIONS: PortfolioPosition[] = [
  {
    position_id: 'POS-1',
    underlying: 'EQ_A',
    instrument_type: 'call',
    side: 'long',
    quantity: 2,
    multiplier: 100,
    spot: 100,
    strike: 100,
    time_to_maturity: 0.75,
    volatility: 0.24,
    rate: 0.05,
    dividend_yield: 0.015,
    entry_price: 7.2,
  },
  {
    position_id: 'POS-2',
    underlying: 'EQ_A',
    instrument_type: 'put',
    side: 'short',
    quantity: 1,
    multiplier: 100,
    spot: 100,
    strike: 95,
    time_to_maturity: 0.5,
    volatility: 0.26,
    rate: 0.05,
    dividend_yield: 0.015,
    entry_price: 4.1,
  },
];

export function PortfolioRiskLabPage() {
  const [positions, setPositions] = useState<PortfolioPosition[]>(DEFAULT_POSITIONS);
  const [spotShockPct, setSpotShockPct] = useState(-5);
  const [volShockPts, setVolShockPts] = useState(4);
  const [rateShockPts, setRateShockPts] = useState(0);
  const [daysDecay, setDaysDecay] = useState(5);

  const [result, setResult] = useState<PortfolioAnalyzeResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const runAnalyze = async (posList = positions) => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase2Api.analyzePortfolio({
        positions: posList,
        scenario_shock: {
          spot_shock_pct: spotShockPct / 100,
          vol_shock_pts: volShockPts / 100,
          rate_shock_pts: rateShockPts / 100,
          div_shock_pts: 0,
          days_decay: daysDecay,
        },
      });
      setResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Portfolio risk calculation failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void runAnalyze();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const updatePos = (idx: number, patch: Partial<PortfolioPosition>) => {
    setPositions((prev) => prev.map((p, i) => (i === idx ? { ...p, ...patch } : p)));
  };

  const addPos = () => {
    setPositions((prev) => [
      ...prev,
      {
        position_id: `POS-${prev.length + 1}`,
        underlying: 'EQ_A',
        instrument_type: 'call',
        side: 'long',
        quantity: 1,
        multiplier: 100,
        spot: 100,
        strike: 105,
        time_to_maturity: 0.5,
        volatility: 0.25,
        rate: 0.05,
        dividend_yield: 0.015,
        entry_price: null,
      },
    ]);
  };

  const removePos = (idx: number) => {
    if (positions.length <= 1) return;
    setPositions((prev) => prev.filter((_, i) => i !== idx));
  };

  const saveExperiment = async () => {
    if (!result) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `Portfolio Stress (${positions.length} pos, dS=${spotShockPct}%, dV=${volShockPts}pt)`,
        category: 'portfolio_risk',
        model: 'BSM Position Valuation + Full Repricing Stress',
        parameters: { positions_count: positions.length, spotShockPct, volShockPts, daysDecay },
        results: {
          total_value: result.total_value,
          dollar_delta: result.aggregated_dollar_delta,
          vega_1pct: result.aggregated_vega_per_1pct,
          scenario_pnl: result.scenario?.scenario_pnl ?? null,
        },
        warnings: result.warnings,
      });
      setNotice(`Saved Experiment #${saved.id}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save experiment.');
    }
  };

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="space-y-4 xl:col-span-5">
          <Panel
            title="Portfolio Positions"
            subtitle="Multi-strike, multi-maturity calls, puts & underlyings with explicit multipliers"
            actions={
              <Button type="button" size="sm" variant="secondary" onClick={addPos}>
                <Plus className="h-3.5 w-3.5" /> Add Position
              </Button>
            }
          >
            <div className="max-h-96 space-y-2.5 overflow-y-auto pr-1">
              {positions.map((pos, idx) => (
                <div key={idx} className="rounded border border-volt-border bg-volt-bg/70 p-2.5 text-xs">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <input
                      aria-label={`Position ${idx + 1} ID`}
                      type="text"
                      value={pos.position_id}
                      onChange={(e) => updatePos(idx, { position_id: e.target.value })}
                      className="h-6 w-20 rounded border border-volt-border bg-volt-panel px-1.5 font-mono text-[11px]"
                    />
                    <input
                      aria-label={`Position ${idx + 1} Underlying`}
                      type="text"
                      value={pos.underlying}
                      onChange={(e) => updatePos(idx, { underlying: e.target.value })}
                      className="h-6 w-20 rounded border border-volt-border bg-volt-panel px-1.5 font-mono text-[11px]"
                    />
                    <select
                      aria-label={`Position ${idx + 1} Side`}
                      value={pos.side}
                      onChange={(e) => updatePos(idx, { side: e.target.value as 'long' | 'short' })}
                      className="h-6 rounded border border-volt-border bg-volt-panel px-1.5 text-[11px]"
                    >
                      <option value="long">Long</option>
                      <option value="short">Short</option>
                    </select>
                    <select
                      aria-label={`Position ${idx + 1} Type`}
                      value={pos.instrument_type}
                      onChange={(e) =>
                        updatePos(idx, {
                          instrument_type: e.target.value as 'call' | 'put' | 'stock',
                          strike: e.target.value === 'stock' ? null : (pos.strike ?? 100),
                        })
                      }
                      className="h-6 rounded border border-volt-border bg-volt-panel px-1.5 text-[11px]"
                    >
                      <option value="call">Call</option>
                      <option value="put">Put</option>
                      <option value="stock">Stock</option>
                    </select>
                    <button
                      type="button"
                      aria-label={`Remove position ${idx + 1}`}
                      disabled={positions.length <= 1}
                      onClick={() => removePos(idx)}
                      className="rounded p-1 text-volt-muted hover:text-volt-rose disabled:opacity-30"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <div className="grid grid-cols-4 gap-1.5">
                    <NumberField label="Qty" min="0.01" value={pos.quantity} onChange={(e) => updatePos(idx, { quantity: Number(e.target.value) })} />
                    <NumberField label="Mult" min="0.01" value={pos.multiplier} onChange={(e) => updatePos(idx, { multiplier: Number(e.target.value) })} />
                    <NumberField label="Spot" min="0.01" value={pos.spot} onChange={(e) => updatePos(idx, { spot: Number(e.target.value) })} />
                    {pos.instrument_type !== 'stock' && (
                      <NumberField label="Strike" min="0.01" value={pos.strike ?? 100} onChange={(e) => updatePos(idx, { strike: Number(e.target.value) })} />
                    )}
                    {pos.instrument_type !== 'stock' && (
                      <>
                        <NumberField label="Mat (yr)" min="0" value={pos.time_to_maturity} onChange={(e) => updatePos(idx, { time_to_maturity: Number(e.target.value) })} />
                        <NumberField label="Vol" min="0" value={pos.volatility} onChange={(e) => updatePos(idx, { volatility: Number(e.target.value) })} />
                        <NumberField label="Rate" value={pos.rate} onChange={(e) => updatePos(idx, { rate: Number(e.target.value) })} />
                        <NumberField label="Div" value={pos.dividend_yield} onChange={(e) => updatePos(idx, { dividend_yield: Number(e.target.value) })} />
                      </>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </Panel>

          <Panel title="Scenario Shock Parameters" subtitle="Before-and-after full nonlinear repricing vs Taylor estimate">
            <div className="grid grid-cols-2 gap-2.5">
              <NumberField label="Spot Shock" unit="%" value={spotShockPct} onChange={(e) => setSpotShockPct(Number(e.target.value))} />
              <NumberField label="Vol Shock" unit="pts" value={volShockPts} onChange={(e) => setVolShockPts(Number(e.target.value))} />
              <NumberField label="Rate Shock" unit="pts" value={rateShockPts} onChange={(e) => setRateShockPts(Number(e.target.value))} />
              <NumberField label="Time Decay" unit="days" min="0" value={daysDecay} onChange={(e) => setDaysDecay(Number(e.target.value))} />
            </div>
            <Button type="button" className="mt-3 w-full" disabled={loading} onClick={() => void runAnalyze()}>
              {loading ? 'Analyzing Portfolio...' : 'Evaluate Portfolio & Stress Scenarios'}
            </Button>
          </Panel>
        </div>

        <div className="space-y-4 xl:col-span-7">
          {error && <AlertBanner variant="error" title="Portfolio Error" message={error} />}
          {notice && <AlertBanner variant="info" title="Saved" message={notice} />}
          {result?.warnings.map((w) => (
            <AlertBanner key={w} variant="warning" title="Portfolio Modeling Warning" message={w} />
          ))}

          {result && (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                <MetricTile label="Theoretical Value" value={formatCurrency(result.total_value)} tone="accent" />
                <MetricTile label="Dollar Delta" value={formatCurrency(result.aggregated_dollar_delta)} sublabel={result.aggregated_delta !== null ? `Δ=${formatNumber(result.aggregated_delta, 2)}` : 'Multi-Underlying'} />
                <MetricTile label="Aggregated Vega" value={formatCurrency(result.aggregated_vega_per_1pct)} sublabel="per +1% vol" />
                <MetricTile label="Daily Theta" value={formatCurrency(result.aggregated_theta_daily)} sublabel="per calendar day" tone={result.aggregated_theta_daily < 0 ? 'negative' : 'positive'} />
                <MetricTile label="Aggregated Rho" value={formatCurrency(result.aggregated_rho_per_1pct)} sublabel="per +1% rate" />
              </div>

              {result.scenario && (
                <Panel
                  title="Before vs After Scenario Analysis"
                  actions={
                    <Button size="sm" variant="secondary" onClick={() => void saveExperiment()}>
                      <FlaskConical className="h-3.5 w-3.5" /> Save Experiment
                    </Button>
                  }
                >
                  <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                    <MetricTile label="Base Value" value={formatCurrency(result.scenario.base_value)} />
                    <MetricTile label="Shocked Value" value={formatCurrency(result.scenario.shocked_value)} />
                    <MetricTile
                      label="Full Repriced P/L"
                      value={formatCurrency(result.scenario.scenario_pnl)}
                      tone={result.scenario.scenario_pnl >= 0 ? 'positive' : 'negative'}
                    />
                    <MetricTile
                      label="Taylor Sensitivity Est."
                      value={formatCurrency(result.scenario.taylor_estimate_pnl)}
                      sublabel="Δ·dS + ½Γ·dS² + ν·dσ + Θ·dt"
                    />
                  </div>
                </Panel>
              )}

              <Panel title="Spot-Volatility Stress Matrix (Portfolio P/L vs Base)">
                <RiskStressHeatmap
                  spotPcts={result.stress_matrix_spot_pcts}
                  volPts={result.stress_matrix_vol_pts}
                  matrix={result.stress_matrix}
                />
              </Panel>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Panel title="Scenario P/L vs Expiration Payoff P/L">
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={result.spot_curve}>
                        <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                        <XAxis dataKey="spot_shock_pct" stroke="#8B95A5" tick={{ fontSize: 10 }} tickFormatter={(v: number) => `${Math.round(v)}%`} />
                        <YAxis stroke="#8B95A5" tick={{ fontSize: 10 }} />
                        <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                        <Legend wrapperStyle={{ fontSize: '11px' }} />
                        <ReferenceLine y={0} stroke="#475569" strokeDasharray="3 3" />
                        <Line type="monotone" dataKey="scenario_pnl" name="Theoretical Scenario P/L" stroke="#38BDF8" dot={false} isAnimationActive={false} />
                        <Line type="linear" dataKey="expiration_payoff_pnl" name="Expiration P/L" stroke="#94A3B8" strokeDasharray="4 4" dot={false} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>

                <Panel title="Position Market Value Contribution">
                  <div className="h-60 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={result.positions}>
                        <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                        <XAxis dataKey="position_id" stroke="#8B95A5" tick={{ fontSize: 11 }} />
                        <YAxis stroke="#8B95A5" tick={{ fontSize: 11 }} />
                        <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                        <ReferenceLine y={0} stroke="#475569" />
                        <Bar dataKey="market_value" name="Market Value ($)" fill="#10B981" isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>
              </div>

              <Panel
                title="Position-Level Valuation & Greeks Breakdown"
                actions={<Badge variant="neutral">{result.by_underlying.length} Underlying(s)</Badge>}
              >
                <div className="overflow-x-auto">
                  <table className="w-full text-left font-mono text-xs tabular-nums">
                    <thead>
                      <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                        <th className="py-2 pr-2">ID</th>
                        <th className="py-2 pr-2">Sym</th>
                        <th className="py-2 pr-2">Pos</th>
                        <th className="py-2 pr-2">Mkt Val</th>
                        <th className="py-2 pr-2">$Delta</th>
                        <th className="py-2 pr-2">Gamma</th>
                        <th className="py-2 pr-2">Vega(1%)</th>
                        <th className="py-2 text-right">Theta/d</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-volt-border/50">
                      {result.positions.map((pv) => (
                        <tr key={pv.position_id}>
                          <td className="py-1.5 pr-2 font-semibold text-volt-text">{pv.position_id}</td>
                          <td className="py-1.5 pr-2">{pv.underlying}</td>
                          <td className="py-1.5 pr-2 uppercase">{pv.side} {pv.instrument_type}</td>
                          <td className="py-1.5 pr-2 text-volt-accent">{formatCurrency(pv.market_value)}</td>
                          <td className="py-1.5 pr-2">{formatCurrency(pv.dollar_delta)}</td>
                          <td className="py-1.5 pr-2">{pv.gamma.toFixed(4)}</td>
                          <td className="py-1.5 pr-2">{formatCurrency(pv.vega_per_1pct)}</td>
                          <td className="py-1.5 text-right">{formatCurrency(pv.theta_daily)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Panel>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
