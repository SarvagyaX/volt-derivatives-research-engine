import { useEffect, useState } from 'react';
import { Download, GitCompare, Play, RefreshCw } from 'lucide-react';
import { AlertBanner } from '@/components/ui/AlertBanner';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Panel } from '@/components/ui/Panel';
import { phase2Api } from '@/services/phase2Api';
import { phase3Api } from '@/services/phase3Api';
import type { ExperimentCompareResponse, ExperimentRecordDto } from '@/types/phase2';

const REPRODUCIBLE_CATEGORIES = new Set([
  'monte_carlo',
  'lsmc_american',
  'pde_pricing',
  'heston',
  'cross_benchmark',
]);

export function ExperimentsPage() {
  const [experiments, setExperiments] = useState<ExperimentRecordDto[]>([]);
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [comparison, setComparison] = useState<ExperimentCompareResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [reproducingId, setReproducingId] = useState<number | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadExperiments = async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await phase2Api.listExperiments();
      setExperiments(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load experiments.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadExperiments();
  }, []);

  const toggleSelect = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id].slice(-6),
    );
  };

  const handleCompare = async () => {
    if (selectedIds.length < 2) return;
    setError(null);
    try {
      const res = await phase2Api.compareExperiments(selectedIds);
      setComparison(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Comparison failed.');
    }
  };

  const handleExportJson = () => {
    const blob = new Blob([JSON.stringify(experiments, null, 2)], {
      type: 'application/json',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'volt_experiments.json';
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleExportCsv = () => {
    window.open(phase3Api.getExperimentsExportUrl('csv'), '_blank', 'noopener,noreferrer');
  };

  const handleReproduce = async (id: number) => {
    setReproducingId(id);
    setError(null);
    setNotice(null);
    try {
      const reproduced = await phase3Api.reproduceExperiment(id);
      setNotice(`Reproduced Experiment #${id} -> new immutable Experiment #${reproduced.id} (${reproduced.runtime_ms?.toFixed(1) ?? '0'} ms).`);
      await loadExperiments();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Experiment reproduction failed.');
    } finally {
      setReproducingId(null);
    }
  };

  return (
    <div className="space-y-4">
      <Panel
        title="Research Experiment Registry"
        subtitle="Immutable experiment records with parameters, dataset checksums, seeds, and results"
        actions={
          <div className="flex flex-wrap gap-2">
            <Button size="sm" variant="secondary" onClick={() => void loadExperiments()}>
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </Button>
            <Button
              size="sm"
              variant="secondary"
              disabled={experiments.length === 0}
              onClick={handleExportJson}
            >
              <Download className="h-3.5 w-3.5" /> Export JSON
            </Button>
            <Button
              size="sm"
              variant="secondary"
              disabled={experiments.length === 0}
              onClick={handleExportCsv}
            >
              <Download className="h-3.5 w-3.5" /> Export CSV
            </Button>
            <Button
              size="sm"
              variant="primary"
              disabled={selectedIds.length < 2}
              onClick={() => void handleCompare()}
            >
              <GitCompare className="h-3.5 w-3.5" /> Compare ({selectedIds.length})
            </Button>
          </div>
        }
      >
        {error && <AlertBanner variant="error" title="Registry Error" message={error} className="mb-3" />}
        {notice && <AlertBanner variant="info" title="Reproducibility Verified" message={notice} className="mb-3" />}

        {experiments.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                  <th className="py-2 pr-2">Pick</th>
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Name</th>
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Model</th>
                  <th className="py-2 pr-3">Seed</th>
                  <th className="py-2 pr-3">Runtime</th>
                  <th className="py-2 pr-3">Key Results</th>
                  <th className="py-2 pr-3">Action</th>
                  <th className="py-2 text-right">Created</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-volt-border/50">
                {experiments.map((exp) => {
                  const checked = selectedIds.includes(exp.id);
                  return (
                    <tr key={exp.id} className="hover:bg-volt-elevated/40">
                      <td className="py-2 pr-2">
                        <input
                          type="checkbox"
                          aria-label={`Select experiment ${exp.id}`}
                          checked={checked}
                          onChange={() => toggleSelect(exp.id)}
                          className="accent-volt-accent"
                        />
                      </td>
                      <td className="py-2 pr-3 font-mono text-volt-accent">#{exp.id}</td>
                      <td className="py-2 pr-3 font-medium text-volt-text">{exp.name}</td>
                      <td className="py-2 pr-3"><Badge variant="neutral">{exp.category}</Badge></td>
                      <td className="py-2 pr-3 text-volt-muted">{exp.model}</td>
                      <td className="py-2 pr-3 font-mono">{exp.seed ?? '—'}</td>
                      <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-volt-muted">
                        {exp.runtime_ms != null ? `${exp.runtime_ms.toFixed(1)} ms` : '—'}
                      </td>
                      <td className="py-2 pr-3 font-mono text-[11px] text-slate-300">
                        {Object.entries(exp.results)
                          .slice(0, 3)
                          .map(([k, v]) => `${k}=${typeof v === 'number' ? v.toFixed(4) : String(v)}`)
                          .join(' | ')}
                      </td>
                      <td className="py-2 pr-3">
                        {REPRODUCIBLE_CATEGORIES.has(exp.category) ? (
                          <Button
                            size="sm"
                            variant="secondary"
                            disabled={reproducingId === exp.id}
                            onClick={() => void handleReproduce(exp.id)}
                          >
                            <Play className="h-3 w-3" /> {reproducingId === exp.id ? 'Running...' : 'Reproduce'}
                          </Button>
                        ) : (
                          <span className="text-[10px] text-slate-500">Manual</span>
                        )}
                      </td>
                      <td className="py-2 text-right font-mono text-[11px] text-slate-500">
                        {new Date(exp.created_at).toLocaleString()}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="rounded border border-dashed border-volt-border px-4 py-8 text-center text-xs text-volt-muted">
            {loading
              ? 'Loading experiments...'
              : 'No experiments saved yet. Run a calculation in IV Surface, Monte Carlo, American Options, PDE, Portfolio Risk, or VaR Lab and click "Save Experiment".'}
          </div>
        )}
      </Panel>

      {comparison && (
        <Panel title="Side-by-Side Experiment Comparison">
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs">
              <thead>
                <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                  <th className="py-2 pr-3">Field</th>
                  {comparison.experiments.map((e) => (
                    <th key={e.id} className="py-2 pr-3 text-volt-accent">
                      #{e.id} {e.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-volt-border/50">
                {comparison.result_keys.map((rk) => (
                  <tr key={`res-${rk}`}>
                    <td className="py-1.5 pr-3 font-sans text-volt-text">result.{rk}</td>
                    {comparison.experiments.map((e) => (
                      <td key={e.id} className="py-1.5 pr-3">
                        {e.results[rk] !== undefined ? String(e.results[rk]) : '—'}
                      </td>
                    ))}
                  </tr>
                ))}
                {comparison.parameter_keys.map((pk) => (
                  <tr key={`param-${pk}`}>
                    <td className="py-1.5 pr-3 font-sans text-volt-muted">param.{pk}</td>
                    {comparison.experiments.map((e) => (
                      <td key={e.id} className="py-1.5 pr-3 text-slate-400">
                        {e.parameters[pk] !== undefined ? String(e.parameters[pk]) : '—'}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Panel>
      )}
    </div>
  );
}
