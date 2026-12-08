import { useEffect, useState, type ChangeEvent } from 'react';
import { Database, Sparkles, Upload } from 'lucide-react';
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
import { formatPct } from '@/lib/utils';
import { voltApi } from '@/services/api';
import type { DatasetMetadata, HistoricalVolatilityResponse } from '@/types/api';

const WINDOW_COLORS = ['#38BDF8', '#10B981', '#F59E0B', '#A855F7'];

export function VolatilityLabPage() {
  const [datasets, setDatasets] = useState<DatasetMetadata[]>([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState<number | null>(null);

  const [sourceDesc, setSourceDesc] = useState('User-uploaded historical closing series');
  const [synthRegime, setSynthRegime] = useState<'low_vol' | 'moderate_vol' | 'high_vol_shock'>(
    'moderate_vol',
  );
  const [windowsText, setWindowsText] = useState('10, 21, 63');
  const [annualizationFactor, setAnnualizationFactor] = useState(252);
  const [estimatorMode, setEstimatorMode] = useState<'sample' | 'population'>('sample');

  const [hvResult, setHvResult] = useState<HistoricalVolatilityResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [uploadNotice, setUploadNotice] = useState<string | null>(null);

  const parseWindows = (): number[] => {
    const parsed = windowsText
      .split(',')
      .map((s) => Number(s.trim()))
      .filter((n) => Number.isInteger(n) && n >= 2);
    return parsed.length > 0 ? parsed : [10, 21, 63];
  };

  const runVolatilityAnalysis = async (dsId: number) => {
    setLoading(true);
    setError(null);
    try {
      const res = await voltApi.computeHistoricalVolatility({
        dataset_id: dsId,
        windows: parseWindows(),
        annualization_factor: annualizationFactor,
        use_sample_std: estimatorMode === 'sample',
      });
      setHvResult(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Volatility computation failed.');
    } finally {
      setLoading(false);
    }
  };

  const refreshDatasets = async (preferredId?: number) => {
    try {
      const list = (await voltApi.listDatasets()).filter(
        (d) => d.dataset_type !== 'option_chain',
      );
      setDatasets(list);
      const fallbackId = list.some((d) => d.id === selectedDatasetId) ? selectedDatasetId : null;
      const targetId = preferredId ?? fallbackId ?? list[0]?.id ?? null;
      if (targetId !== null) {
        setSelectedDatasetId(targetId);
        await runVolatilityAnalysis(targetId);
      } else {
        setSelectedDatasetId(null);
        setHvResult(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to list datasets.');
    }
  };

  useEffect(() => {
    void refreshDatasets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setError(null);
    setUploadNotice(null);
    try {
      const meta = await voltApi.uploadDatasetCsv(file, sourceDesc);
      setUploadNotice(
        `Validated and imported '${meta.name}' (${meta.row_count} rows, SHA-256 ${meta.sha256_checksum.slice(0, 12)}...).`,
      );
      await refreshDatasets(meta.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'CSV upload validation failed.');
    } finally {
      setLoading(false);
      e.target.value = '';
    }
  };

  const handleGenerateSynthetic = async () => {
    setLoading(true);
    setError(null);
    setUploadNotice(null);
    try {
      const meta = await voltApi.generateSyntheticDataset({
        regime: synthRegime,
        days: 252,
        initial_spot: 100,
        seed: 42,
      });
      await refreshDatasets(meta.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate synthetic dataset.');
    } finally {
      setLoading(false);
    }
  };

  const activeDataset = datasets.find((d) => d.id === selectedDatasetId) ?? hvResult?.dataset ?? null;

  const chartData = (hvResult?.series ?? []).map((pt) => {
    const row: Record<string, string | number | null> = {
      date: pt.date,
      price: pt.price,
    };
    for (const w of hvResult?.windows ?? []) {
      const val = pt.rolling_vols[String(w)];
      row[`w_${w}`] = val !== null && val !== undefined ? Number((val * 100).toFixed(4)) : null;
    }
    return row;
  });

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <div className="space-y-4 xl:col-span-4">
          <Panel
            title="1. User-Imported CSV Data"
            subtitle="Requires date & price (or close) columns; validates ordering, duplicates & positive values"
          >
            <div className="space-y-2.5">
              <div className="space-y-1">
                <label htmlFor="csv-source" className="text-[11px] font-medium text-volt-muted">
                  Source Description
                </label>
                <input
                  id="csv-source"
                  type="text"
                  value={sourceDesc}
                  onChange={(e) => setSourceDesc(e.target.value)}
                  className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2.5 text-xs text-volt-text outline-none focus:border-volt-accent"
                />
              </div>

              <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-volt-border bg-volt-bg/70 px-3 py-3 text-xs font-medium text-volt-text transition-colors hover:border-volt-accent">
                <Upload className="h-4 w-4 text-volt-accent" />
                <span>Select CSV File to Import &amp; Validate</span>
                <input
                  type="file"
                  accept=".csv,text/csv"
                  onChange={(e) => void handleFileUpload(e)}
                  className="hidden"
                />
              </label>
            </div>
          </Panel>

          <Panel
            title="2. Synthetic Demonstration Data"
            subtitle="Simulated Geometric Brownian Motion series — never real market data"
            actions={<Badge variant="warning">Simulated</Badge>}
          >
            <div className="space-y-2.5">
              <SegmentedControl<'low_vol' | 'moderate_vol' | 'high_vol_shock'>
                label="Synthetic Volatility Regime"
                value={synthRegime}
                onChange={setSynthRegime}
                options={[
                  { value: 'low_vol', label: 'Low (14%)' },
                  { value: 'moderate_vol', label: 'Mod (22%)' },
                  { value: 'high_vol_shock', label: 'Shock (38%)' },
                ]}
              />
              <Button
                type="button"
                variant="secondary"
                className="w-full"
                disabled={loading}
                onClick={() => void handleGenerateSynthetic()}
              >
                <Sparkles className="h-3.5 w-3.5 text-volt-amber" />
                Generate Synthetic Demo Series
              </Button>
            </div>
          </Panel>

          <Panel title="Volatility Parameters" subtitle="HV = std(log returns) × √(annualization)">
            <div className="space-y-2.5">
              <div className="space-y-1">
                <label htmlFor="rolling-windows" className="text-[11px] font-medium text-volt-muted">
                  Rolling Windows (comma-separated days)
                </label>
                <input
                  id="rolling-windows"
                  type="text"
                  value={windowsText}
                  onChange={(e) => setWindowsText(e.target.value)}
                  className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2.5 font-mono text-xs text-volt-text outline-none focus:border-volt-accent"
                />
              </div>

              <NumberField
                label="Annualization Factor"
                unit="days/yr"
                min="1"
                max="366"
                value={annualizationFactor}
                onChange={(e) => setAnnualizationFactor(Number(e.target.value))}
              />

              <SegmentedControl<'sample' | 'population'>
                label="Standard Deviation Estimator"
                value={estimatorMode}
                onChange={setEstimatorMode}
                options={[
                  { value: 'sample', label: 'Sample (ddof=1)' },
                  { value: 'population', label: 'Population (ddof=0)' },
                ]}
              />

              <Button
                type="button"
                className="w-full"
                disabled={loading || selectedDatasetId === null}
                onClick={() => selectedDatasetId !== null && void runVolatilityAnalysis(selectedDatasetId)}
              >
                Recalculate Historical Volatility
              </Button>
            </div>
          </Panel>
        </div>

        <div className="space-y-4 xl:col-span-8">
          {error && <AlertBanner variant="error" title="Dataset / Calculation Error" message={error} />}
          {uploadNotice && <AlertBanner variant="info" title="CSV Imported" message={uploadNotice} />}

          {activeDataset?.is_synthetic && (
            <AlertBanner
              variant="warning"
              title="SYNTHETIC DEMONSTRATION DATASET ACTIVE"
              message={activeDataset.source_description}
            />
          )}

          {/* Dataset Selector & Integrity Metadata */}
          <Panel
            title="Active Dataset & Integrity Metadata"
            subtitle="Stored datasets with SHA-256 checksum and explicit data-mode badge"
          >
            {datasets.length > 0 ? (
              <div className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  {datasets.map((ds) => {
                    const active = ds.id === selectedDatasetId;
                    return (
                      <button
                        key={ds.id}
                        type="button"
                        onClick={() => {
                          setSelectedDatasetId(ds.id);
                          void runVolatilityAnalysis(ds.id);
                        }}
                        className={`flex items-center gap-2 rounded border px-2.5 py-1.5 text-xs transition-colors ${
                          active
                            ? 'border-volt-accent bg-volt-elevated text-volt-text'
                            : 'border-volt-border bg-volt-bg text-volt-muted hover:text-volt-text'
                        }`}
                      >
                        <Database className="h-3.5 w-3.5" />
                        <span>{ds.name}</span>
                        <Badge variant={ds.is_synthetic ? 'warning' : 'success'}>
                          {ds.is_synthetic ? 'SYNTHETIC DEMO' : 'USER CSV'}
                        </Badge>
                      </button>
                    );
                  })}
                </div>

                {activeDataset && (
                  <div className="grid grid-cols-1 gap-2 rounded border border-volt-border/70 bg-volt-bg/60 p-3 text-[11px] sm:grid-cols-2">
                    <div>
                      <span className="text-volt-muted">Date Range: </span>
                      <span className="font-mono text-volt-text">
                        {activeDataset.start_date} → {activeDataset.end_date} ({activeDataset.row_count} rows)
                      </span>
                    </div>
                    <div className="truncate">
                      <span className="text-volt-muted">SHA-256: </span>
                      <span className="font-mono text-slate-400">{activeDataset.sha256_checksum}</span>
                    </div>
                  </div>
                )}
              </div>
            ) : (
              <div className="rounded border border-dashed border-volt-border p-4 text-center text-xs text-volt-muted">
                No datasets loaded yet. Upload a CSV price series or generate a clearly labelled synthetic demonstration series on the left.
              </div>
            )}
          </Panel>

          {hvResult && (
            <>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <MetricTile
                  label="Full-Sample Annualized Vol"
                  value={formatPct(hvResult.full_sample_annualized_vol, 2)}
                  sublabel={`Daily: ${formatPct(hvResult.full_sample_daily_vol, 3)}`}
                  tone="accent"
                />
                <MetricTile
                  label="Log Return Observations"
                  value={String(hvResult.returns_count)}
                  sublabel={`From ${hvResult.observations_count} prices`}
                />
                <MetricTile
                  label="Estimator"
                  value={hvResult.ddof === 1 ? 'Sample (N-1)' : 'Pop (N)'}
                  sublabel={`Factor: √${hvResult.annualization_factor}`}
                />
                <MetricTile
                  label="Mean Daily Log Return"
                  value={formatPct(hvResult.mean_daily_log_return, 4)}
                  sublabel="r_t = ln(P_t / P_{t-1})"
                />
              </div>

              <Panel
                title="Rolling Annualized Realized Volatility (%)"
                subtitle="Comparison across selected rolling windows"
              >
                <div className="h-72 w-full">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart
                      data={chartData}
                      margin={{ top: 10, right: 20, left: 10, bottom: 10 }}
                    >
                      <CartesianGrid stroke="#1E2530" strokeDasharray="3 3" />
                      <XAxis dataKey="date" stroke="#8B95A5" tick={{ fontSize: 11 }} minTickGap={28} />
                      <YAxis
                        stroke="#8B95A5"
                        tick={{ fontSize: 11 }}
                        tickFormatter={(v: number) => `${v.toFixed(1)}%`}
                      />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#10141B',
                          borderColor: '#232B38',
                          fontSize: '12px',
                        }}
                        formatter={(val: number, name: string) => [`${val.toFixed(2)}%`, name]}
                      />
                      <Legend wrapperStyle={{ fontSize: '12px' }} />
                      {hvResult.windows.map((w, idx) => (
                        <Line
                          key={w}
                          type="monotone"
                          dataKey={`w_${w}`}
                          name={`${w}-Day Rolling HV`}
                          stroke={WINDOW_COLORS[idx % WINDOW_COLORS.length]}
                          strokeWidth={1.9}
                          dot={false}
                          connectNulls={false}
                          isAnimationActive={false}
                        />
                      ))}
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </Panel>

              <Panel title="Rolling Window Summary">
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                        <th className="py-2 pr-3">Window</th>
                        <th className="py-2 pr-3">Latest</th>
                        <th className="py-2 pr-3">Mean</th>
                        <th className="py-2 pr-3">Min</th>
                        <th className="py-2 pr-3">Max</th>
                        <th className="py-2 text-right">Valid Points</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-volt-border/50 font-mono text-[11px] tabular-nums">
                      {hvResult.window_summaries.map((ws) => (
                        <tr key={ws.window}>
                          <td className="py-2 pr-3 font-sans font-medium text-volt-text">
                            {ws.window} days
                          </td>
                          <td className="py-2 pr-3 text-volt-accent">
                            {formatPct(ws.latest_annualized_vol, 2)}
                          </td>
                          <td className="py-2 pr-3">{formatPct(ws.mean_annualized_vol, 2)}</td>
                          <td className="py-2 pr-3">{formatPct(ws.min_annualized_vol, 2)}</td>
                          <td className="py-2 pr-3">{formatPct(ws.max_annualized_vol, 2)}</td>
                          <td className="py-2 text-right text-volt-muted">{ws.valid_points}</td>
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
