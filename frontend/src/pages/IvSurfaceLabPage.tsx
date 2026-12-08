import { useEffect, useState, type ChangeEvent } from 'react';
import { FlaskConical, Sparkles, Upload } from 'lucide-react';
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
import { PlotlySurfaceChart } from '@/components/charts/PlotlySurfaceChart';
import { AlertBanner } from '@/components/ui/AlertBanner';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { MetricTile } from '@/components/ui/MetricTile';
import { NumberField } from '@/components/ui/NumberField';
import { Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { formatNumber, formatPct } from '@/lib/utils';
import { phase2Api } from '@/services/phase2Api';
import type { DatasetMetadata } from '@/types/api';
import type { SurfaceBuildResponse, SurfaceEvaluateResponse } from '@/types/phase2';

export function IvSurfaceLabPage() {
  const [optionChains, setOptionChains] = useState<DatasetMetadata[]>([]);
  const [selectedChainId, setSelectedChainId] = useState<number | null>(null);
  const [priceSource, setPriceSource] = useState<'mid' | 'last'>('mid');
  const [sourceDesc, setSourceDesc] = useState('User-uploaded option-chain CSV');

  const [spot, setSpot] = useState(100);
  const [rate, setRate] = useState(0.04);
  const [divYield, setDivYield] = useState(0.015);
  const [skewSlope, setSkewSlope] = useState(-0.18);
  const [curvature, setCurvature] = useState(0.22);
  const [enforceSsviConstraints, setEnforceSsviConstraints] = useState(true);
  const [surfaceMode, setSurfaceMode] = useState<'pchip' | 'ssvi'>('pchip');
  const [underlyingFilter, setUnderlyingFilter] = useState('');

  const [surface, setSurface] = useState<SurfaceBuildResponse | null>(null);
  const [selectedMaturityIdx, setSelectedMaturityIdx] = useState(0);

  const [queryStrike, setQueryStrike] = useState(100);
  const [queryMaturity, setQueryMaturity] = useState(0.5);
  const [evalRes, setEvalRes] = useState<SurfaceEvaluateResponse | null>(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadChains = async () => {
    try {
      const list = await phase2Api.listDatasetsByType('option_chain');
      setOptionChains(list);
    } catch {
      // non-fatal
    }
  };

  const buildSynthetic = async () => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const res = await phase2Api.buildSurface({
        use_synthetic_demo: true,
        spot,
        rate,
        dividend_yield: divYield,
        synthetic_skew_slope: skewSlope,
        synthetic_curvature: curvature,
        strike_grid_points: 25,
        fit_svi_slices: true,
        fit_joint_ssvi: true,
        enforce_ssvi_constraints: enforceSsviConstraints,
      });
      setSurface(res);
      setSelectedMaturityIdx(0);
      setSelectedChainId(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to build synthetic IV surface.');
    } finally {
      setLoading(false);
    }
  };

  const buildFromDataset = async (dsId: number, uOverride?: string) => {
    setLoading(true);
    setError(null);
    const chosenUnderlying = (uOverride ?? underlyingFilter).trim();
    try {
      const res = await phase2Api.buildSurface({
        dataset_id: dsId,
        ...(chosenUnderlying ? { underlying: chosenUnderlying } : {}),
        strike_grid_points: 25,
        fit_svi_slices: true,
        fit_joint_ssvi: true,
        enforce_ssvi_constraints: enforceSsviConstraints,
      });
      setSurface(res);
      setSelectedMaturityIdx(0);
      setSelectedChainId(dsId);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to build surface from option-chain dataset.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadChains();
    void buildSynthetic();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUploadChain = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const meta = await phase2Api.uploadOptionChainCsv(file, sourceDesc, priceSource);
      setNotice(`Imported option chain '${meta.name}' (${meta.row_count} contracts, SHA-256 ${meta.sha256_checksum.slice(0, 10)}...).`);
      await loadChains();
      await buildFromDataset(meta.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Option-chain CSV validation failed.');
    } finally {
      setLoading(false);
      e.target.value = '';
    }
  };

  const handleEvaluate = async () => {
    setError(null);
    try {
      const res = await phase2Api.evaluateSurfacePoint({
        ...(selectedChainId ? { dataset_id: selectedChainId } : { use_synthetic_demo: true, spot, rate, dividend_yield: divYield }),
        query_strike: queryStrike,
        query_maturity: queryMaturity,
      });
      setEvalRes(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Surface evaluation failed.');
    }
  };

  const handleSaveExperiment = async () => {
    if (!surface) return;
    try {
      const saved = await phase2Api.createExperiment({
        name: `IV Surface (${surface.maturities_grid.length} exp, ${surface.is_synthetic ? 'Synthetic' : 'User'})`,
        category: 'iv_surface',
        model: 'Raw SVI + PCHIP Surface',
        parameters: { spot: surface.spot, rate: surface.rate, maturities: surface.maturities_grid },
        results: {
          valid_quotes: surface.extracted_points.length - surface.rejected_count,
          rejected_quotes: surface.rejected_count,
          calendar_arbitrage_free: surface.arbitrage_report.calendar_arbitrage_free,
        },
        diagnostics: { svi_slices: surface.svi_fits.length },
        warnings: surface.arbitrage_report.overall_warnings,
        dataset_id: selectedChainId,
      });
      setNotice(`Saved Experiment #${saved.id}: '${saved.name}' to Registry.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save experiment.');
    }
  };

  const activeSvi = surface?.svi_fits[selectedMaturityIdx] ?? null;

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="space-y-4 xl:col-span-4">
          <Panel
            title="Option-Chain CSV Import"
            subtitle="Requires observation_date, underlying, spot, strike, expiry, option_type + bid/ask or last_price"
          >
            <div className="space-y-2.5">
              <SegmentedControl<'mid' | 'last'>
                label="Quote Price Preference"
                value={priceSource}
                onChange={setPriceSource}
                options={[
                  { value: 'mid', label: 'Bid/Ask Mid' },
                  { value: 'last', label: 'Last Price' },
                ]}
              />
              <div className="space-y-1">
                <label htmlFor="oc-source" className="text-[11px] font-medium text-volt-muted">
                  Source Description
                </label>
                <input
                  id="oc-source"
                  type="text"
                  value={sourceDesc}
                  onChange={(e) => setSourceDesc(e.target.value)}
                  className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2.5 text-xs text-volt-text outline-none focus:border-volt-accent"
                />
              </div>
              <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-volt-border bg-volt-bg/70 px-3 py-2.5 text-xs font-medium text-volt-text hover:border-volt-accent">
                <Upload className="h-4 w-4 text-volt-accent" />
                <span>Upload Option-Chain CSV</span>
                <input type="file" accept=".csv,text/csv" onChange={(e) => void handleUploadChain(e)} className="hidden" />
              </label>
              <div className="space-y-1 pt-1">
                <label htmlFor="surface-underlying" className="text-[11px] font-medium text-volt-muted">
                  Underlying Filter (optional, e.g. SYNTH_EQ_A)
                </label>
                <input
                  id="surface-underlying"
                  type="text"
                  value={underlyingFilter}
                  onChange={(e) => setUnderlyingFilter(e.target.value)}
                  placeholder="All / First Underlying"
                  className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2.5 text-xs text-volt-text outline-none focus:border-volt-accent"
                />
              </div>
              {optionChains.length > 0 && (
                <div className="space-y-1">
                  <span className="text-[11px] text-volt-muted">Saved Option Chains</span>
                  <div className="flex flex-wrap gap-1.5">
                    {optionChains.map((c) => (
                      <Button key={c.id} size="sm" variant={selectedChainId === c.id ? 'primary' : 'secondary'} onClick={() => void buildFromDataset(c.id)}>
                        {c.name}
                      </Button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </Panel>

          <Panel
            title="Synthetic Surface Demo Controls"
            subtitle="Parametric volatility skew generator — clearly labelled simulated data"
            actions={<Badge variant="warning">Simulated</Badge>}
          >
            <div className="space-y-2.5">
              <div className="grid grid-cols-2 gap-2">
                <NumberField label="Spot (S)" unit="$" value={spot} min="1" onChange={(e) => setSpot(Number(e.target.value))} />
                <NumberField label="Rate (r)" unit="dec" value={rate} onChange={(e) => setRate(Number(e.target.value))} />
                <NumberField label="Div Yield (q)" unit="dec" value={divYield} onChange={(e) => setDivYield(Number(e.target.value))} />
                <NumberField label="Skew Slope" value={skewSlope} onChange={(e) => setSkewSlope(Number(e.target.value))} />
              </div>
              <NumberField label="Smile Curvature" value={curvature} min="0" onChange={(e) => setCurvature(Number(e.target.value))} />
              <label className="flex items-center gap-2 text-xs text-volt-text">
                <input
                  type="checkbox"
                  checked={enforceSsviConstraints}
                  onChange={(e) => setEnforceSsviConstraints(e.target.checked)}
                  className="accent-volt-accent"
                />
                <span>Enforce SSVI Sufficient Constraints &amp; Monotone θ(T)</span>
              </label>
              <Button type="button" className="w-full" disabled={loading} onClick={() => void buildSynthetic()}>
                <Sparkles className="h-3.5 w-3.5" />
                {loading ? 'Calibrating Surface & SVI...' : 'Build Synthetic Surface & Fit SVI'}
              </Button>
            </div>
          </Panel>

          <Panel title="Surface Point Interpolator" subtitle="Query implied volatility with extrapolation diagnostics">
            <div className="space-y-2.5">
              <div className="grid grid-cols-2 gap-2">
                <NumberField label="Query Strike" unit="$" min="0.01" value={queryStrike} onChange={(e) => setQueryStrike(Number(e.target.value))} />
                <NumberField label="Query Maturity" unit="yr" min="0.01" value={queryMaturity} onChange={(e) => setQueryMaturity(Number(e.target.value))} />
              </div>
              <Button type="button" variant="secondary" className="w-full" onClick={() => void handleEvaluate()}>
                Interpolate IV
              </Button>
              {evalRes && (
                <div className="rounded border border-volt-border bg-volt-bg p-2.5 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-volt-muted">Interpolated IV</span>
                    <span className="font-mono font-semibold text-volt-accent">{formatPct(evalRes.interpolated_iv, 2)}</span>
                  </div>
                  {evalRes.warning && <p className="mt-1 text-[11px] text-volt-amber">{evalRes.warning}</p>}
                </div>
              )}
            </div>
          </Panel>
        </div>

        <div className="space-y-4 xl:col-span-8">
          {error && <AlertBanner variant="error" title="Surface Error" message={error} />}
          {notice && <AlertBanner variant="info" title="Notice" message={notice} />}

          {surface?.is_synthetic && (
            <AlertBanner
              variant="warning"
              title="SYNTHETIC SURFACE DATA ACTIVE"
              message="Built from parametric simulated option quotes — never real exchange quotes."
            />
          )}

          {surface && (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <MetricTile
                  label="Valid Quotes Extracted"
                  value={`${surface.extracted_points.length - surface.rejected_count}/${surface.extracted_points.length}`}
                  sublabel={`Rejected: ${surface.rejected_count}`}
                  tone="accent"
                />
                <MetricTile
                  label="Calendar Arbitrage"
                  value={surface.arbitrage_report.calendar_arbitrage_free ? 'None Detected' : 'VIOLATION'}
                  tone={surface.arbitrage_report.calendar_arbitrage_free ? 'positive' : 'negative'}
                />
                <MetricTile
                  label="Butterfly Arbitrage"
                  value={Object.keys(surface.arbitrage_report.butterfly_violations_by_maturity).length === 0 ? 'None Detected' : 'VIOLATION'}
                  tone={Object.keys(surface.arbitrage_report.butterfly_violations_by_maturity).length === 0 ? 'positive' : 'negative'}
                />
                <MetricTile
                  label="Maturity Slices"
                  value={String(surface.maturities_grid.length)}
                  sublabel={`SVI Calibrated: ${surface.svi_fits.length}`}
                />
              </div>

              <Panel
                title="Interactive 3D Implied Volatility Surface"
                subtitle="Drag to rotate, scroll to zoom, hover for strike/maturity/IV values"
                actions={
                  <div className="flex flex-wrap items-center gap-2">
                    {surface.ssvi_iv_grid && (
                      <div className="flex rounded border border-volt-border bg-volt-bg p-0.5 text-[11px]">
                        <button
                          type="button"
                          onClick={() => setSurfaceMode('pchip')}
                          className={`rounded px-2 py-0.5 ${surfaceMode === 'pchip' ? 'bg-volt-elevated text-volt-accent' : 'text-volt-muted'}`}
                        >
                          Observed PCHIP
                        </button>
                        <button
                          type="button"
                          onClick={() => setSurfaceMode('ssvi')}
                          className={`rounded px-2 py-0.5 ${surfaceMode === 'ssvi' ? 'bg-volt-elevated text-volt-accent' : 'text-volt-muted'}`}
                        >
                          Joint SSVI
                        </button>
                      </div>
                    )}
                    <Button size="sm" variant="secondary" onClick={() => void handleSaveExperiment()}>
                      <FlaskConical className="h-3.5 w-3.5" /> Save Experiment
                    </Button>
                  </div>
                }
              >
                <PlotlySurfaceChart
                  strikes={surface.strikes_grid}
                  maturities={surface.maturities_grid}
                  ivGrid={surfaceMode === 'ssvi' && surface.ssvi_iv_grid ? surface.ssvi_iv_grid : surface.iv_grid}
                />
              </Panel>

              {surface.ssvi_fit && (
                <Panel
                  title="Joint Power-Law SSVI vs Per-Slice Raw SVI"
                  subtitle={`SSVI Constrained=${surface.ssvi_fit.constrained_mode ? 'On' : 'Off'} | Optimizer iters: ${surface.ssvi_fit.iterations}`}
                  actions={
                    <Badge
                      variant={
                        surface.ssvi_fit.arbitrage_report.numerical_calendar_arbitrage_free &&
                        surface.ssvi_fit.arbitrage_report.numerical_butterfly_arbitrage_free
                          ? 'success'
                          : 'warning'
                      }
                    >
                      {surface.ssvi_fit.arbitrage_report.sufficient_conditions_satisfied
                        ? 'Theorem 4.2 Sufficient OK'
                        : surface.ssvi_fit.arbitrage_report.numerical_butterfly_arbitrage_free &&
                            surface.ssvi_fit.arbitrage_report.numerical_calendar_arbitrage_free
                          ? 'Numerically Arb-Free'
                          : 'Arbitrage Violation'}
                    </Badge>
                  }
                >
                  <div className="grid grid-cols-2 gap-3 pb-3 sm:grid-cols-4">
                    <MetricTile
                      label="Joint SSVI RMSE(IV)"
                      value={formatPct(surface.ssvi_fit.rmse_iv, 3)}
                      sublabel={`Max err: ${formatPct(surface.ssvi_fit.max_abs_iv_error, 3)}`}
                      tone="accent"
                    />
                    <MetricTile
                      label="Raw SVI Overall RMSE"
                      value={surface.raw_svi_overall_rmse_iv != null ? formatPct(surface.raw_svi_overall_rmse_iv, 3) : '—'}
                      sublabel={`${surface.svi_fits.length} independent slices`}
                    />
                    <MetricTile
                      label="SSVI Global Params"
                      value={`ρ=${formatNumber(surface.ssvi_fit.params.rho, 3)}`}
                      sublabel={`η=${formatNumber(surface.ssvi_fit.params.eta, 3)}, γ=${formatNumber(surface.ssvi_fit.params.gamma, 3)}`}
                    />
                    <MetricTile
                      label="Min Gatheral g(k)"
                      value={formatNumber(surface.ssvi_fit.arbitrage_report.min_g_value, 4)}
                      sublabel={`Min Δθ: ${formatNumber(surface.ssvi_fit.arbitrage_report.min_calendar_diff, 5)}`}
                      tone={surface.ssvi_fit.arbitrage_report.min_g_value >= 0 ? 'positive' : 'negative'}
                    />
                  </div>

                  <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                    <div>
                      <div className="mb-1 text-[11px] font-medium uppercase tracking-wide text-volt-muted">
                        SSVI IV Residuals vs Log-Moneyness (bps)
                      </div>
                      <div className="h-48 w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <LineChart
                            data={surface.ssvi_fit.points.map((p) => ({
                              k: Number(p.log_moneyness.toFixed(3)),
                              residual_bps: Number((p.iv_residual * 10000).toFixed(2)),
                            }))}
                          >
                            <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                            <XAxis dataKey="k" stroke="#8B95A5" tick={{ fontSize: 10 }} />
                            <YAxis stroke="#8B95A5" tick={{ fontSize: 10 }} />
                            <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '11px' }} />
                            <Line type="monotone" dataKey="residual_bps" name="SSVI IV Residual (bps)" stroke="#38BDF8" dot={{ r: 2 }} strokeWidth={1.5} isAnimationActive={false} />
                          </LineChart>
                        </ResponsiveContainer>
                      </div>
                    </div>

                    <div className="space-y-2 rounded border border-volt-border bg-volt-bg p-3 text-[11px]">
                      <div className="font-semibold uppercase tracking-wide text-volt-muted">
                        Arbitrage Constraint Provenance
                      </div>
                      <div>
                        <span className="text-slate-400">Enforced during fit: </span>
                        <span className="text-volt-text">
                          {surface.ssvi_fit.arbitrage_report.constraints_enforced_in_calibration.join('; ') || 'None (unconstrained diagnostic run)'}
                        </span>
                      </div>
                      <div>
                        <span className="text-slate-400">Post-fit numerical checks: </span>
                        <span className="text-volt-text">
                          {surface.ssvi_fit.arbitrage_report.post_calibration_checks_performed.join('; ')}
                        </span>
                      </div>
                      <div className="text-slate-400">{surface.ssvi_fit.arbitrage_report.sufficient_condition_note}</div>
                      {surface.ssvi_fit.arbitrage_report.unresolved_violations.length > 0 && (
                        <AlertBanner
                          variant="error"
                          title="Arbitrage Violations Detected"
                          message={surface.ssvi_fit.arbitrage_report.unresolved_violations.join(' | ')}
                        />
                      )}
                    </div>
                  </div>
                </Panel>
              )}

              {activeSvi && (
                <Panel
                  title={`SVI Smile Calibration — T = ${activeSvi.maturity_years.toFixed(3)}y`}
                  subtitle={`RMSE(IV): ${formatPct(activeSvi.rmse_iv, 3)} | Gatheral Butterfly Free: ${activeSvi.arbitrage.butterfly_arbitrage_free ? 'Yes' : 'No'}`}
                  actions={
                    <div className="flex flex-wrap gap-1">
                      {surface.svi_fits.map((sf, idx) => (
                        <button
                          key={sf.maturity_years}
                          type="button"
                          onClick={() => setSelectedMaturityIdx(idx)}
                          className={`rounded border px-2 py-0.5 font-mono text-[11px] ${
                            idx === selectedMaturityIdx
                              ? 'border-volt-accent bg-volt-elevated text-volt-accent'
                              : 'border-volt-border text-volt-muted'
                          }`}
                        >
                          {sf.maturity_years.toFixed(2)}y
                        </button>
                      ))}
                    </div>
                  }
                >
                  <div className="grid grid-cols-5 gap-2 pb-3 text-center font-mono text-[11px]">
                    <div className="rounded border border-volt-border bg-volt-bg p-1.5">a={formatNumber(activeSvi.params.a, 4)}</div>
                    <div className="rounded border border-volt-border bg-volt-bg p-1.5">b={formatNumber(activeSvi.params.b, 4)}</div>
                    <div className="rounded border border-volt-border bg-volt-bg p-1.5">ρ={formatNumber(activeSvi.params.rho, 4)}</div>
                    <div className="rounded border border-volt-border bg-volt-bg p-1.5">m={formatNumber(activeSvi.params.m, 4)}</div>
                    <div className="rounded border border-volt-border bg-volt-bg p-1.5">σ={formatNumber(activeSvi.params.sigma, 4)}</div>
                  </div>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart
                        data={activeSvi.points.map((pt) => ({
                          strike: pt.strike,
                          observed: Number((pt.observed_iv * 100).toFixed(3)),
                          fitted: Number((pt.fitted_iv * 100).toFixed(3)),
                        }))}
                      >
                        <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                        <XAxis dataKey="strike" stroke="#8B95A5" tick={{ fontSize: 11 }} />
                        <YAxis stroke="#8B95A5" tick={{ fontSize: 11 }} tickFormatter={(v: number) => `${v.toFixed(1)}%`} />
                        <Tooltip contentStyle={{ backgroundColor: '#10141B', borderColor: '#232B38', fontSize: '12px' }} />
                        <Legend wrapperStyle={{ fontSize: '12px' }} />
                        <Line type="monotone" dataKey="observed" name="Observed IV (%)" stroke="#38BDF8" strokeWidth={2} isAnimationActive={false} />
                        <Line type="monotone" dataKey="fitted" name="SVI Fitted IV (%)" stroke="#F59E0B" strokeDasharray="4 4" strokeWidth={2} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </Panel>
              )}

              <Panel title="ATM Term Structure & Skew Diagnostics">
                <div className="overflow-x-auto">
                  <table className="w-full text-left font-mono text-xs tabular-nums">
                    <thead>
                      <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                        <th className="py-2 pr-3">Maturity</th>
                        <th className="py-2 pr-3">ATM IV</th>
                        <th className="py-2 pr-3">90-110 Skew</th>
                        <th className="py-2 pr-3">Min IV</th>
                        <th className="py-2 pr-3">Max IV</th>
                        <th className="py-2 text-right">Quotes</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-volt-border/50">
                      {surface.term_structure.map((row) => (
                        <tr key={row.maturity_years}>
                          <td className="py-1.5 pr-3">{row.maturity_years.toFixed(3)}y</td>
                          <td className="py-1.5 pr-3 text-volt-accent">{formatPct(row.atm_iv, 2)}</td>
                          <td className="py-1.5 pr-3">{row.skew_90_110 !== null ? formatPct(row.skew_90_110, 2) : '—'}</td>
                          <td className="py-1.5 pr-3">{formatPct(row.min_iv, 2)}</td>
                          <td className="py-1.5 pr-3">{formatPct(row.max_iv, 2)}</td>
                          <td className="py-1.5 text-right text-volt-muted">{row.valid_quotes}</td>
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
