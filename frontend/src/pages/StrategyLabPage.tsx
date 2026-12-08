import { useEffect, useState } from 'react';
import { Plus, Trash2 } from 'lucide-react';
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
import { formatCurrency } from '@/lib/utils';
import { voltApi } from '@/services/api';
import type {
  InstrumentType,
  PositionSide,
  StrategyLeg,
  StrategyPayoffResponse,
  StrategyPreset,
} from '@/types/api';

export function StrategyLabPage() {
  const [presets, setPresets] = useState<StrategyPreset[]>([]);
  const [selectedPreset, setSelectedPreset] = useState<string>('iron_condor');
  const [strategyName, setStrategyName] = useState<string>('Iron Condor');
  const [legs, setLegs] = useState<StrategyLeg[]>([
    { instrument_type: 'put', side: 'long', quantity: 1, multiplier: 100, strike: 85, premium: 1.1, entry_price: null },
    { instrument_type: 'put', side: 'short', quantity: 1, multiplier: 100, strike: 95, premium: 2.9, entry_price: null },
    { instrument_type: 'call', side: 'short', quantity: 1, multiplier: 100, strike: 105, premium: 3.1, entry_price: null },
    { instrument_type: 'call', side: 'long', quantity: 1, multiplier: 100, strike: 115, premium: 1.2, entry_price: null },
  ]);
  const [minSpot, setMinSpot] = useState<number>(65);
  const [maxSpot, setMaxSpot] = useState<number>(135);
  const [comparePresetId, setComparePresetId] = useState<string>('none');

  const [result, setResult] = useState<StrategyPayoffResponse | null>(null);
  const [compareResult, setCompareResult] = useState<StrategyPayoffResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAnalysis = async (
    currentName = strategyName,
    currentLegs = legs,
    sMin = minSpot,
    sMax = maxSpot,
    cmpId = comparePresetId,
    presetList = presets,
  ) => {
    setLoading(true);
    setError(null);
    try {
      const mainRes = await voltApi.analyzeStrategyPayoff({
        strategy_name: currentName,
        legs: currentLegs,
        min_spot: sMin,
        max_spot: sMax,
        points: 101,
      });
      setResult(mainRes);

      if (cmpId !== 'none') {
        const cmpPreset = presetList.find((p) => p.preset_id === cmpId);
        if (cmpPreset) {
          const cmpRes = await voltApi.analyzeStrategyPayoff({
            strategy_name: cmpPreset.strategy_name,
            legs: cmpPreset.legs,
            min_spot: sMin,
            max_spot: sMax,
            points: 101,
          });
          setCompareResult(cmpRes);
        }
      } else {
        setCompareResult(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Strategy calculation failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const init = async () => {
      try {
        const res = await voltApi.getStrategyPresets(100, 100);
        setPresets(res.presets);
        const initial = res.presets.find((p) => p.preset_id === 'iron_condor') ?? res.presets[0];
        if (initial) {
          setSelectedPreset(initial.preset_id);
          setStrategyName(initial.strategy_name);
          setLegs(initial.legs);
          await runAnalysis(initial.strategy_name, initial.legs, minSpot, maxSpot, 'none', res.presets);
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Failed to load strategy presets.');
      }
    };
    void init();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectPreset = (presetId: string) => {
    setSelectedPreset(presetId);
    const found = presets.find((p) => p.preset_id === presetId);
    if (found) {
      setStrategyName(found.strategy_name);
      setLegs(found.legs);
      void runAnalysis(found.strategy_name, found.legs, minSpot, maxSpot, comparePresetId, presets);
    }
  };

  const updateLeg = (idx: number, patch: Partial<StrategyLeg>) => {
    setLegs((prev) =>
      prev.map((leg, i) => (i === idx ? { ...leg, ...patch } : leg)),
    );
  };

  const addLeg = () => {
    setSelectedPreset('custom');
    setStrategyName('Custom Multi-Leg Strategy');
    setLegs((prev) => [
      ...prev,
      {
        instrument_type: 'call',
        side: 'long',
        quantity: 1,
        multiplier: 100,
        strike: 100,
        premium: 5.0,
        entry_price: null,
      },
    ]);
  };

  const removeLeg = (idx: number) => {
    if (legs.length <= 1) return;
    setSelectedPreset('custom');
    setLegs((prev) => prev.filter((_, i) => i !== idx));
  };

  const mergedChartData = (result?.curve ?? []).map((pt) => {
    const cmpPoint = compareResult?.curve.find((c) => Math.abs(c.spot - pt.spot) < 1e-4);
    return {
      spot: pt.spot,
      expiration_payoff: pt.expiration_payoff,
      net_pnl: pt.net_pnl,
      compare_pnl: cmpPoint?.net_pnl,
    };
  });

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Panel
          title="Strategy & Leg Configuration"
          subtitle="11 named presets or custom multi-leg portfolios with explicit contract multipliers"
          className="xl:col-span-5"
        >
          <div className="space-y-3">
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="preset-select" className="text-[11px] font-medium text-volt-muted">
                  Strategy Preset
                </label>
                <select
                  id="preset-select"
                  value={selectedPreset}
                  onChange={(e) => handleSelectPreset(e.target.value)}
                  className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2 text-xs text-volt-text outline-none focus:border-volt-accent"
                >
                  {presets.map((p) => (
                    <option key={p.preset_id} value={p.preset_id}>
                      {p.strategy_name}
                    </option>
                  ))}
                  <option value="custom">Custom Strategy</option>
                </select>
              </div>

              <div className="space-y-1">
                <label htmlFor="compare-select" className="text-[11px] font-medium text-volt-muted">
                  Compare Overlay (Optional)
                </label>
                <select
                  id="compare-select"
                  value={comparePresetId}
                  onChange={(e) => {
                    const nextCmp = e.target.value;
                    setComparePresetId(nextCmp);
                    void runAnalysis(strategyName, legs, minSpot, maxSpot, nextCmp, presets);
                  }}
                  className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2 text-xs text-volt-text outline-none focus:border-volt-accent"
                >
                  <option value="none">None</option>
                  {presets.map((p) => (
                    <option key={p.preset_id} value={p.preset_id}>
                      {p.strategy_name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <NumberField
                label="Min Spot Range"
                unit="$"
                min="0"
                step="any"
                value={minSpot}
                onChange={(e) => setMinSpot(Number(e.target.value))}
              />
              <NumberField
                label="Max Spot Range"
                unit="$"
                min="1"
                step="any"
                value={maxSpot}
                onChange={(e) => setMaxSpot(Number(e.target.value))}
              />
            </div>

            <div className="space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-[11px] font-medium text-volt-muted">
                  Option / Stock Legs ({legs.length})
                </span>
                <Button type="button" size="sm" variant="secondary" onClick={addLeg}>
                  <Plus className="h-3.5 w-3.5" />
                  Add Leg
                </Button>
              </div>

              <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                {legs.map((leg, idx) => (
                  <div
                    key={idx}
                    className="rounded border border-volt-border bg-volt-bg/70 p-2.5 text-xs"
                  >
                    <div className="mb-2 flex items-center justify-between gap-2">
                      <span className="font-mono text-[11px] text-volt-accent">
                        Leg {idx + 1}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <select
                          aria-label={`Leg ${idx + 1} side`}
                          value={leg.side}
                          onChange={(e) =>
                            updateLeg(idx, { side: e.target.value as PositionSide })
                          }
                          className="h-6 rounded border border-volt-border bg-volt-panel px-1.5 text-[11px]"
                        >
                          <option value="long">Long</option>
                          <option value="short">Short</option>
                        </select>
                        <select
                          aria-label={`Leg ${idx + 1} instrument`}
                          value={leg.instrument_type}
                          onChange={(e) => {
                            const inst = e.target.value as InstrumentType;
                            updateLeg(idx, {
                              instrument_type: inst,
                              strike: inst === 'stock' ? null : (leg.strike ?? 100),
                              entry_price: inst === 'stock' ? (leg.entry_price ?? 100) : null,
                            });
                          }}
                          className="h-6 rounded border border-volt-border bg-volt-panel px-1.5 text-[11px]"
                        >
                          <option value="call">Call</option>
                          <option value="put">Put</option>
                          <option value="stock">Stock</option>
                        </select>
                        <button
                          type="button"
                          aria-label={`Remove leg ${idx + 1}`}
                          disabled={legs.length <= 1}
                          onClick={() => removeLeg(idx)}
                          className="rounded p-1 text-volt-muted hover:text-volt-rose disabled:opacity-30"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    <div className="grid grid-cols-4 gap-1.5">
                      <NumberField
                        label="Qty"
                        min="0.01"
                        step="any"
                        value={leg.quantity}
                        onChange={(e) => updateLeg(idx, { quantity: Number(e.target.value) })}
                      />
                      <NumberField
                        label="Mult"
                        min="0.01"
                        step="any"
                        value={leg.multiplier}
                        onChange={(e) => updateLeg(idx, { multiplier: Number(e.target.value) })}
                      />
                      {leg.instrument_type === 'stock' ? (
                        <NumberField
                          label="Entry"
                          min="0.01"
                          step="any"
                          value={leg.entry_price ?? 100}
                          onChange={(e) =>
                            updateLeg(idx, { entry_price: Number(e.target.value) })
                          }
                        />
                      ) : (
                        <>
                          <NumberField
                            label="Strike"
                            min="0.01"
                            step="any"
                            value={leg.strike ?? 100}
                            onChange={(e) =>
                              updateLeg(idx, { strike: Number(e.target.value) })
                            }
                          />
                          <NumberField
                            label="Prem"
                            min="0"
                            step="any"
                            value={leg.premium}
                            onChange={(e) =>
                              updateLeg(idx, { premium: Number(e.target.value) })
                            }
                          />
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>

            <Button
              type="button"
              className="w-full"
              disabled={loading}
              onClick={() => void runAnalysis()}
            >
              {loading ? 'Evaluating Strategy...' : 'Compute Payoff & Net P/L'}
            </Button>
          </div>
        </Panel>

        <div className="space-y-4 xl:col-span-7">
          {error && <AlertBanner variant="error" title="Strategy Error" message={error} />}

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <MetricTile
              label={result?.premium_cashflow_label ?? 'Net Option Cashflow'}
              value={formatCurrency(result?.net_option_premium)}
              tone={
                (result?.net_option_premium ?? 0) > 0
                  ? 'positive'
                  : (result?.net_option_premium ?? 0) < 0
                    ? 'warning'
                    : 'default'
              }
            />
            <MetricTile
              label="Max Profit"
              value={
                result?.is_max_profit_unbounded
                  ? 'Unbounded'
                  : formatCurrency(result?.max_profit)
              }
              tone="positive"
            />
            <MetricTile
              label="Max Loss"
              value={
                result?.is_max_loss_unbounded
                  ? 'Unbounded'
                  : formatCurrency(result?.max_loss)
              }
              tone="negative"
            />
            <MetricTile
              label="Breakeven Point(s)"
              value={
                result && result.breakeven_points.length > 0
                  ? result.breakeven_points.map((b) => `$${b.toFixed(2)}`).join(', ')
                  : 'None'
              }
              tone="accent"
            />
          </div>

          <Panel
            title={`${result?.strategy_name ?? strategyName} — Expiration Payoff vs Net P/L`}
            subtitle="Net P/L includes initial option premium debit/credit; Expiration Payoff excludes option premiums"
            actions={
              compareResult && (
                <Badge variant="accent">Overlay: {compareResult.strategy_name}</Badge>
              )
            }
          >
            <div className="h-80 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={mergedChartData}
                  margin={{ top: 10, right: 20, left: 10, bottom: 10 }}
                >
                  <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                  <XAxis
                    dataKey="spot"
                    stroke="#8B95A5"
                    tick={{ fontSize: 11 }}
                    tickFormatter={(v: number) => `$${v.toFixed(0)}`}
                  />
                  <YAxis
                    stroke="#8B95A5"
                    tick={{ fontSize: 11 }}
                    tickFormatter={(v: number) => `$${v.toFixed(0)}`}
                  />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: '#10141B',
                      borderColor: '#232B38',
                      fontSize: '12px',
                    }}
                    formatter={(val: number, name: string) => [formatCurrency(val), name]}
                    labelFormatter={(lbl: number) => `Terminal Spot: $${lbl.toFixed(2)}`}
                  />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  <ReferenceLine y={0} stroke="#475569" strokeDasharray="4 4" />
                  <Line
                    type="linear"
                    dataKey="net_pnl"
                    name="Net P/L (incl. premium)"
                    stroke="#38BDF8"
                    strokeWidth={2.2}
                    dot={false}
                    isAnimationActive={false}
                  />
                  <Line
                    type="linear"
                    dataKey="expiration_payoff"
                    name="Expiration Payoff (excl. option prem)"
                    stroke="#94A3B8"
                    strokeDasharray="5 4"
                    strokeWidth={1.6}
                    dot={false}
                    isAnimationActive={false}
                  />
                  {compareResult && (
                    <Line
                      type="linear"
                      dataKey="compare_pnl"
                      name={`${compareResult.strategy_name} Net P/L`}
                      stroke="#F59E0B"
                      strokeWidth={1.8}
                      dot={false}
                      isAnimationActive={false}
                    />
                  )}
                </LineChart>
              </ResponsiveContainer>
            </div>

            {result && (
              <ul className="mt-3 space-y-1 border-t border-volt-border/70 pt-2.5 text-[11px] text-volt-muted">
                {result.notes.map((n) => (
                  <li key={n}>• {n}</li>
                ))}
              </ul>
            )}
          </Panel>
        </div>
      </div>
    </div>
  );
}
