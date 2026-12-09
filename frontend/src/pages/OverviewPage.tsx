import { useEffect, useState } from 'react';
import { ArrowRight, CheckCircle2, RefreshCw } from 'lucide-react';
import { AlertBanner } from '@/components/ui/AlertBanner';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { MetricTile } from '@/components/ui/MetricTile';
import { Panel } from '@/components/ui/Panel';
import type { PageId } from '@/components/layout/TerminalShell';
import { formatPct } from '@/lib/utils';
import { voltApi } from '@/services/api';
import type { OptionContractParams, OverviewSummaryResponse } from '@/types/api';

interface OverviewPageProps {
  onNavigate: (page: PageId) => void;
  onLoadScenario: (params: OptionContractParams) => void;
}

export function OverviewPage({ onNavigate, onLoadScenario }: OverviewPageProps) {
  const [data, setData] = useState<OverviewSummaryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOverview = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await voltApi.getOverview();
      setData(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to reach VOLT backend.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadOverview();
  }, []);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-volt-border bg-volt-panel p-4">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono text-sm font-bold tracking-wider text-volt-accent">
              VOLT WORKSTATION
            </span>
            <Badge variant="success">
              {data?.engine_status ?? (loading ? 'checking' : 'offline')}
            </Badge>
          </div>
          <p className="mt-1 text-xs text-volt-muted">
            Quantitative derivatives pricing, analytical &amp; finite-difference Greeks,
            implied volatility inversion, multi-leg payoff modeling, and realized volatility analytics.
          </p>
        </div>
        <Button variant="secondary" size="sm" onClick={() => void loadOverview()}>
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh Status
        </Button>
      </div>

      {error && (
        <AlertBanner
          variant="error"
          title="Backend Connection Error"
          message={error}
        />
      )}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <MetricTile
          label="Pricing Engine Status"
          value={data ? 'Operational' : loading ? 'Checking...' : 'Unavailable'}
          sublabel={`API v${data?.version ?? '0.1.0'}`}
          tone={data ? 'positive' : 'warning'}
        />
        <MetricTile
          label="Mathematical Modules"
          value={data ? String(data.supported_models.length) : '6'}
          sublabel="BSM, CRR, Greeks, IV, Payoff, HV"
          tone="accent"
        />
        <MetricTile
          label="Stored Datasets"
          value={data ? String(data.datasets_count) : '0'}
          sublabel="User CSVs & Synthetic Demos"
        />
        <MetricTile
          label="Recent Calculations"
          value={data ? String(data.recent_calculations.length) : '0'}
          sublabel="Persisted in Database"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        <Panel
          title="Supported Quantitative Engines"
          subtitle="Independent mathematical modules verified against closed-form & finite-difference benchmarks"
          className="lg:col-span-6"
        >
          <ul className="space-y-2">
            {(data?.supported_models ?? []).map((model) => (
              <li
                key={model}
                className="flex items-center gap-2 rounded border border-volt-border/60 bg-volt-bg/50 px-3 py-2 text-xs text-volt-text"
              >
                <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-volt-emerald" />
                <span>{model}</span>
              </li>
            ))}
          </ul>

          <div className="mt-4 grid grid-cols-2 gap-2 sm:grid-cols-3">
            {(
              [
                ['pricing', 'Pricing Lab'],
                ['greeks', 'Greeks Lab'],
                ['implied-vol', 'Implied Vol'],
                ['strategies', 'Strategy Lab'],
                ['volatility', 'Volatility Lab'],
                ['iv-surface', 'IV Surface'],
                ['heston', 'Heston SV Lab'],
                ['datasets', 'Dataset Manager'],
                ['monte-carlo', 'Monte Carlo'],
                ['american', 'American LSMC'],
                ['pde', 'PDE Pricing'],
                ['benchmarks', 'Benchmark Lab'],
                ['portfolio', 'Portfolio Risk'],
                ['var-es', 'VaR & ES'],
                ['experiments', 'Experiments'],
                ['docs', 'Research Docs'],
              ] as [PageId, string][]
            ).map(([page, title]) => (
              <Button
                key={page}
                variant="secondary"
                size="sm"
                className="justify-between"
                onClick={() => onNavigate(page)}
              >
                <span>{title}</span>
                <ArrowRight className="h-3 w-3 text-volt-accent" />
              </Button>
            ))}
          </div>
        </Panel>

        <Panel
          title="Sample Research Scenarios"
          subtitle="Clearly labelled synthetic reference contracts for immediate Pricing Lab inspection"
          className="lg:col-span-6"
        >
          <div className="space-y-2.5">
            {(data?.sample_scenarios ?? []).map((sc) => (
              <div
                key={sc.id}
                className="flex flex-col justify-between gap-2 rounded border border-volt-border bg-volt-bg/60 p-3 sm:flex-row sm:items-center"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-xs font-semibold text-volt-text">
                      {sc.label}
                    </span>
                    <Badge variant="warning">Synthetic Reference</Badge>
                  </div>
                  <p className="mt-0.5 text-[11px] text-volt-muted">{sc.description}</p>
                  <div className="mt-1 font-mono text-[11px] text-slate-400 tabular-nums">
                    {sc.option_type.toUpperCase()} • S={sc.spot} K={sc.strike} T={sc.time_to_maturity}y r={formatPct(sc.rate)} q={formatPct(sc.dividend_yield)} σ={formatPct(sc.volatility)}
                  </div>
                </div>
                <Button
                  size="sm"
                  variant="primary"
                  className="shrink-0"
                  onClick={() => {
                    onLoadScenario({
                      spot: sc.spot,
                      strike: sc.strike,
                      time_to_maturity: sc.time_to_maturity,
                      rate: sc.rate,
                      dividend_yield: sc.dividend_yield,
                      volatility: sc.volatility,
                      option_type: sc.option_type,
                    });
                    onNavigate('pricing');
                  }}
                >
                  Open in Lab
                </Button>
              </div>
            ))}
          </div>
        </Panel>
      </div>

      <Panel
        title="Recent Research Calculations"
        subtitle="Audit trail persisted from live API executions"
      >
        {data && data.recent_calculations.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-volt-border text-[11px] uppercase text-volt-muted">
                  <th className="py-2 pr-3">Category</th>
                  <th className="py-2 pr-3">Calculation</th>
                  <th className="py-2 pr-3">Result Summary</th>
                  <th className="py-2 text-right">Timestamp (UTC)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-volt-border/50">
                {data.recent_calculations.map((calc) => (
                  <tr key={calc.id} className="hover:bg-volt-elevated/40">
                    <td className="py-2 pr-3">
                      <Badge variant="neutral">{calc.category}</Badge>
                    </td>
                    <td className="py-2 pr-3 font-medium text-volt-text">{calc.title}</td>
                    <td className="py-2 pr-3 font-mono text-[11px] text-volt-muted tabular-nums">
                      {calc.summary}
                    </td>
                    <td className="py-2 text-right font-mono text-[11px] text-slate-500">
                      {new Date(calc.created_at).toLocaleString()}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="rounded border border-dashed border-volt-border px-4 py-6 text-center text-xs text-volt-muted">
            No calculations logged yet. Run a valuation in Pricing Lab, Greeks Lab, Implied Vol Lab, or Strategy Lab to populate the research audit trail.
          </div>
        )}
      </Panel>
    </div>
  );
}
