import { useEffect, useState, type ChangeEvent } from 'react';
import { Database, Sparkles, Upload } from 'lucide-react';
import { AlertBanner } from '@/components/ui/AlertBanner';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { MetricTile } from '@/components/ui/MetricTile';
import { Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { formatNumber, formatPct } from '@/lib/utils';
import { voltApi } from '@/services/api';
import { phase2Api } from '@/services/phase2Api';
import { phase3Api } from '@/services/phase3Api';
import type { DatasetMetadata } from '@/types/api';
import type { OptionChainInspectResponse } from '@/types/phase3';

export function DatasetManagerPage() {
  const [datasets, setDatasets] = useState<DatasetMetadata[]>([]);
  const [selectedChainId, setSelectedChainId] = useState<number | null>(null);
  const [inspectData, setInspectData] = useState<OptionChainInspectResponse | null>(null);
  const [underlyingFilter, setUnderlyingFilter] = useState<string>('');
  const [obsDateFilter, setObsDateFilter] = useState<string>('');

  const [priceSource, setPriceSource] = useState<'mid' | 'last'>('mid');
  const [sourceDesc, setSourceDesc] = useState('User-uploaded multi-asset option chain CSV');

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadAllDatasets = async () => {
    try {
      const list = await voltApi.listDatasets();
      setDatasets(list);
      const firstChain = list.find((d) => d.dataset_type === 'option_chain');
      if (firstChain && selectedChainId === null) {
        await handleInspectChain(firstChain.id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to list datasets.');
    }
  };

  const handleInspectChain = async (
    datasetId: number,
    uOverride?: string,
    dOverride?: string,
  ) => {
    setLoading(true);
    setError(null);
    setSelectedChainId(datasetId);
    try {
      const res = await phase3Api.inspectOptionChain(datasetId, {
        ...(uOverride ? { underlying: uOverride } : {}),
        ...(dOverride ? { observation_date: dOverride } : {}),
        extract_iv: true,
        limit: 120,
      });
      setInspectData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to inspect option chain.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadAllDatasets();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleUploadOptionChain = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const meta = await phase2Api.uploadOptionChainCsv(file, sourceDesc, priceSource);
      setNotice(
        `Uploaded Option-Chain '${meta.name}' (${meta.row_count} contracts, SHA-256 ${meta.sha256_checksum.slice(0, 12)}...).`,
      );
      setUnderlyingFilter('');
      setObsDateFilter('');
      await loadAllDatasets();
      await handleInspectChain(meta.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Option-chain CSV validation failed.');
    } finally {
      setLoading(false);
      e.target.value = '';
    }
  };

  const handleUploadHistorical = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const meta = await voltApi.uploadDatasetCsv(file, 'User-uploaded historical price CSV');
      setNotice(
        `Uploaded Historical Prices '${meta.name}' (${meta.row_count} rows, SHA-256 ${meta.sha256_checksum.slice(0, 12)}...).`,
      );
      await loadAllDatasets();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Historical CSV validation failed.');
    } finally {
      setLoading(false);
      e.target.value = '';
    }
  };

  const handleGenerateMultiAsset = async () => {
    setLoading(true);
    setError(null);
    setNotice(null);
    try {
      const meta = await phase2Api.generateSyntheticOptionChain(100, 0.04, 0.015, true);
      setNotice(`Generated Multi-Asset Synthetic Option-Chain #${meta.id} (${meta.row_count} contracts).`);
      setUnderlyingFilter('');
      setObsDateFilter('');
      await loadAllDatasets();
      await handleInspectChain(meta.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to generate synthetic multi-asset chain.');
    } finally {
      setLoading(false);
    }
  };

  const optionChains = datasets.filter((d) => d.dataset_type === 'option_chain');
  const historicalSets = datasets.filter((d) => d.dataset_type !== 'option_chain');

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
      <div className="space-y-4 xl:col-span-4">
        <Panel
          title="Multi-Asset Option-Chain Ingestion"
          subtitle="Upload real CSVs or inspect stored multi-asset option contracts & per-contract IV"
        >
          <div className="space-y-3">
            <SegmentedControl<'mid' | 'last'>
              label="Quote Selection Policy"
              value={priceSource}
              onChange={setPriceSource}
              options={[
                { value: 'mid', label: 'Bid/Ask Mid' },
                { value: 'last', label: 'Last Price' },
              ]}
            />
            <div className="space-y-1">
              <label htmlFor="dm-source-desc" className="text-[11px] font-medium text-volt-muted">
                Dataset Provenance Note
              </label>
              <input
                id="dm-source-desc"
                type="text"
                value={sourceDesc}
                onChange={(e) => setSourceDesc(e.target.value)}
                className="h-8 w-full rounded border border-volt-border bg-volt-bg px-2.5 text-xs text-volt-text outline-none focus:border-volt-accent"
              />
            </div>

            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-volt-border bg-volt-bg/70 px-3 py-2.5 text-xs font-medium text-volt-text hover:border-volt-accent">
              <Upload className="h-4 w-4 text-volt-accent" />
              <span>Upload Option-Chain CSV</span>
              <input
                data-testid="option-chain-file-input"
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => void handleUploadOptionChain(e)}
                className="hidden"
              />
            </label>

            <label className="flex cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-volt-border bg-volt-bg/70 px-3 py-2.5 text-xs font-medium text-volt-text hover:border-volt-accent">
              <Upload className="h-4 w-4 text-slate-400" />
              <span>Upload Historical Prices CSV</span>
              <input
                data-testid="historical-file-input"
                type="file"
                accept=".csv,text/csv"
                onChange={(e) => void handleUploadHistorical(e)}
                className="hidden"
              />
            </label>

            <Button
              type="button"
              variant="secondary"
              className="w-full"
              disabled={loading}
              onClick={() => void handleGenerateMultiAsset()}
            >
              <Sparkles className="h-3.5 w-3.5" />
              Generate Multi-Asset Demo (SYNTH_EQ_A / B)
            </Button>
          </div>
        </Panel>

        <Panel title="Dataset Catalog" subtitle="Click any Option-Chain dataset to inspect contracts & IVs">
          <div className="space-y-2 text-xs">
            <div className="text-[11px] font-semibold uppercase tracking-wide text-volt-muted">
              Option-Chain Datasets ({optionChains.length})
            </div>
            {optionChains.map((ds) => (
              <button
                key={ds.id}
                type="button"
                onClick={() => {
                  setUnderlyingFilter('');
                  setObsDateFilter('');
                  void handleInspectChain(ds.id);
                }}
                className={`flex w-full items-center justify-between rounded border px-2.5 py-2 text-left transition ${
                  selectedChainId === ds.id
                    ? 'border-volt-accent bg-volt-elevated text-volt-text'
                    : 'border-volt-border bg-volt-bg text-volt-muted hover:border-slate-600'
                }`}
              >
                <span className="truncate font-medium">{ds.name}</span>
                <div className="flex items-center gap-1.5">
                  <Badge variant={ds.is_synthetic ? 'warning' : 'success'}>
                    {ds.is_synthetic ? 'SYNTH' : 'CSV'}
                  </Badge>
                  <span className="font-mono text-[10px]">{ds.row_count}</span>
                </div>
              </button>
            ))}

            <div className="pt-2 text-[11px] font-semibold uppercase tracking-wide text-volt-muted">
              Historical Price Datasets ({historicalSets.length})
            </div>
            {historicalSets.map((ds) => (
              <div
                key={ds.id}
                className="flex items-center justify-between rounded border border-volt-border bg-volt-bg px-2.5 py-1.5 text-volt-muted"
              >
                <span className="truncate">{ds.name}</span>
                <Badge variant={ds.is_synthetic ? 'warning' : 'success'}>
                  {ds.row_count} rows
                </Badge>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <div className="space-y-4 xl:col-span-8">
        {error && <AlertBanner variant="error" title="Dataset Validation Error" message={error} />}
        {notice && <AlertBanner variant="info" title="Ingestion Complete" message={notice} />}

        {inspectData ? (
          <>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <MetricTile
                label="Total / Filtered Contracts"
                value={`${inspectData.filtered_contracts} / ${inspectData.total_contracts}`}
                sublabel={inspectData.is_synthetic ? 'SYNTHETIC DEMO' : 'USER UPLOADED'}
                tone="accent"
              />
              <MetricTile
                label="Underlyings Detected"
                value={String(inspectData.underlyings.length)}
                sublabel={inspectData.underlyings.join(', ')}
              />
              <MetricTile
                label="Valid BSM IVs Solved"
                value={`${inspectData.valid_iv_count} / ${inspectData.contracts.length}`}
                sublabel={`Observation dates: ${inspectData.observation_dates.length}`}
                tone="positive"
              />
              <MetricTile
                label="SHA-256 Provenance"
                value={inspectData.sha256_checksum.slice(0, 10)}
                sublabel={inspectData.name}
              />
            </div>

            <Panel
              title={`Contract-Level Option Chain Inspector — ${inspectData.name}`}
              subtitle="Filter by underlying ticker and observation date; per-contract IV solved via hybrid Newton-Raphson + Brent"
              actions={
                <div className="flex flex-wrap gap-2">
                  <select
                    aria-label="Filter by Underlying"
                    value={underlyingFilter}
                    onChange={(e) => {
                      const val = e.target.value;
                      setUnderlyingFilter(val);
                      if (selectedChainId !== null) {
                        void handleInspectChain(selectedChainId, val || undefined, obsDateFilter || undefined);
                      }
                    }}
                    className="h-7 rounded border border-volt-border bg-volt-bg px-2 text-xs text-volt-text"
                  >
                    <option value="">All Underlyings</option>
                    {inspectData.underlyings.map((u) => (
                      <option key={u} value={u}>
                        {u} ({inspectData.underlying_counts[u] ?? 0})
                      </option>
                    ))}
                  </select>
                  <select
                    aria-label="Filter by Observation Date"
                    value={obsDateFilter}
                    onChange={(e) => {
                      const val = e.target.value;
                      setObsDateFilter(val);
                      if (selectedChainId !== null) {
                        void handleInspectChain(selectedChainId, underlyingFilter || undefined, val || undefined);
                      }
                    }}
                    className="h-7 rounded border border-volt-border bg-volt-bg px-2 text-xs text-volt-text"
                  >
                    <option value="">All Dates</option>
                    {inspectData.observation_dates.map((d) => (
                      <option key={d} value={d}>
                        {d}
                      </option>
                    ))}
                  </select>
                </div>
              }
            >
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs tabular-nums">
                  <thead>
                    <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                      <th className="py-2 pr-2">Date</th>
                      <th className="py-2 pr-2">Sym</th>
                      <th className="py-2 pr-2">Type</th>
                      <th className="py-2 pr-2">Spot</th>
                      <th className="py-2 pr-2">Strike</th>
                      <th className="py-2 pr-2">T (yr)</th>
                      <th className="py-2 pr-2">Price ({inspectData.contracts[0]?.price_source_used ?? 'mid'})</th>
                      <th className="py-2 pr-2">Solved IV</th>
                      <th className="py-2 text-right">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-volt-border/50">
                    {inspectData.contracts.map((c, idx) => (
                      <tr key={`${c.underlying}-${c.expiry}-${c.strike}-${c.option_type}-${idx}`} className="hover:bg-volt-elevated/40">
                        <td className="py-1.5 pr-2 text-slate-400">{c.observation_date}</td>
                        <td className="py-1.5 pr-2 font-semibold text-volt-accent">{c.underlying}</td>
                        <td className="py-1.5 pr-2 uppercase">{c.option_type}</td>
                        <td className="py-1.5 pr-2">{formatNumber(c.spot, 2)}</td>
                        <td className="py-1.5 pr-2">{formatNumber(c.strike, 2)}</td>
                        <td className="py-1.5 pr-2">{c.maturity_years.toFixed(3)}</td>
                        <td className="py-1.5 pr-2">{formatNumber(c.selected_price, 4)}</td>
                        <td className="py-1.5 pr-2 text-volt-text">
                          {c.implied_volatility != null ? formatPct(c.implied_volatility, 2) : '—'}
                        </td>
                        <td className="py-1.5 text-right">
                          <Badge variant={c.iv_converged ? 'success' : 'warning'}>
                            {c.iv_converged ? 'OK' : c.iv_error ?? 'No Root'}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Panel>
          </>
        ) : (
          <Panel title="Option-Chain Inspector" subtitle="Upload an option-chain CSV or generate a synthetic multi-asset demo">
            <div className="flex flex-col items-center gap-2 py-10 text-center text-xs text-volt-muted">
              <Database className="h-6 w-6 text-slate-500" />
              <p>No option-chain dataset selected yet.</p>
            </div>
          </Panel>
        )}
      </div>
    </div>
  );
}
