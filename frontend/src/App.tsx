import { lazy, Suspense, useEffect, useState } from 'react';
import { TerminalShell, type PageId } from '@/components/layout/TerminalShell';
import { voltApi } from '@/services/api';
import type { OptionContractParams } from '@/types/api';

const OverviewPage = lazy(() =>
  import('@/pages/OverviewPage').then((m) => ({ default: m.OverviewPage })),
);
const PricingLabPage = lazy(() =>
  import('@/pages/PricingLabPage').then((m) => ({ default: m.PricingLabPage })),
);
const GreeksLabPage = lazy(() =>
  import('@/pages/GreeksLabPage').then((m) => ({ default: m.GreeksLabPage })),
);
const ImpliedVolatilityLabPage = lazy(() =>
  import('@/pages/ImpliedVolatilityLabPage').then((m) => ({
    default: m.ImpliedVolatilityLabPage,
  })),
);
const StrategyLabPage = lazy(() =>
  import('@/pages/StrategyLabPage').then((m) => ({ default: m.StrategyLabPage })),
);
const VolatilityLabPage = lazy(() =>
  import('@/pages/VolatilityLabPage').then((m) => ({ default: m.VolatilityLabPage })),
);
const IvSurfaceLabPage = lazy(() =>
  import('@/pages/IvSurfaceLabPage').then((m) => ({ default: m.IvSurfaceLabPage })),
);
const HestonLabPage = lazy(() =>
  import('@/pages/HestonLabPage').then((m) => ({ default: m.HestonLabPage })),
);
const DatasetManagerPage = lazy(() =>
  import('@/pages/DatasetManagerPage').then((m) => ({ default: m.DatasetManagerPage })),
);
const MonteCarloLabPage = lazy(() =>
  import('@/pages/MonteCarloLabPage').then((m) => ({ default: m.MonteCarloLabPage })),
);
const AmericanOptionsLabPage = lazy(() =>
  import('@/pages/AmericanOptionsLabPage').then((m) => ({
    default: m.AmericanOptionsLabPage,
  })),
);
const PdePricingLabPage = lazy(() =>
  import('@/pages/PdePricingLabPage').then((m) => ({ default: m.PdePricingLabPage })),
);
const ModelBenchmarkLabPage = lazy(() =>
  import('@/pages/ModelBenchmarkLabPage').then((m) => ({
    default: m.ModelBenchmarkLabPage,
  })),
);
const PortfolioRiskLabPage = lazy(() =>
  import('@/pages/PortfolioRiskLabPage').then((m) => ({
    default: m.PortfolioRiskLabPage,
  })),
);
const VarEsLabPage = lazy(() =>
  import('@/pages/VarEsLabPage').then((m) => ({ default: m.VarEsLabPage })),
);
const ExperimentsPage = lazy(() =>
  import('@/pages/ExperimentsPage').then((m) => ({ default: m.ExperimentsPage })),
);
const ResearchDocsPage = lazy(() =>
  import('@/pages/ResearchDocsPage').then((m) => ({ default: m.ResearchDocsPage })),
);

const DEFAULT_CONTRACT: OptionContractParams = {
  spot: 100,
  strike: 100,
  time_to_maturity: 1.0,
  rate: 0.05,
  dividend_yield: 0.02,
  volatility: 0.25,
  option_type: 'call',
};

function PageLoader() {
  return (
    <div
      role="status"
      className="flex h-64 items-center justify-center rounded-lg border border-volt-border bg-volt-panel text-xs text-volt-muted"
    >
      Loading quantitative research module...
    </div>
  );
}

export function App() {
  const [activePage, setActivePage] = useState<PageId>('overview');
  const [contract, setContract] = useState<OptionContractParams>(DEFAULT_CONTRACT);
  const [engineStatus, setEngineStatus] = useState<'operational' | 'offline' | 'checking'>(
    'checking',
  );
  const [version, setVersion] = useState<string>('1.0.0');

  useEffect(() => {
    const check = async () => {
      try {
        const overview = await voltApi.getOverview();
        setEngineStatus('operational');
        setVersion(overview.version);
      } catch {
        setEngineStatus('offline');
      }
    };
    void check();
  }, []);

  return (
    <TerminalShell
      activePage={activePage}
      onNavigate={setActivePage}
      engineStatus={engineStatus}
      version={version}
    >
      <Suspense fallback={<PageLoader />}>
        {activePage === 'overview' && (
          <OverviewPage
            onNavigate={setActivePage}
            onLoadScenario={(scenario) => setContract(scenario)}
          />
        )}
        {activePage === 'pricing' && (
          <PricingLabPage contract={contract} onChangeContract={setContract} />
        )}
        {activePage === 'greeks' && (
          <GreeksLabPage contract={contract} onChangeContract={setContract} />
        )}
        {activePage === 'implied-vol' && <ImpliedVolatilityLabPage />}
        {activePage === 'strategies' && <StrategyLabPage />}
        {activePage === 'volatility' && <VolatilityLabPage />}
        {activePage === 'iv-surface' && <IvSurfaceLabPage />}
        {activePage === 'heston' && <HestonLabPage />}
        {activePage === 'datasets' && <DatasetManagerPage />}
        {activePage === 'monte-carlo' && (
          <MonteCarloLabPage contract={contract} onChangeContract={setContract} />
        )}
        {activePage === 'american' && (
          <AmericanOptionsLabPage contract={contract} onChangeContract={setContract} />
        )}
        {activePage === 'pde' && (
          <PdePricingLabPage contract={contract} onChangeContract={setContract} />
        )}
        {activePage === 'benchmarks' && <ModelBenchmarkLabPage />}
        {activePage === 'portfolio' && <PortfolioRiskLabPage />}
        {activePage === 'var-es' && <VarEsLabPage />}
        {activePage === 'experiments' && <ExperimentsPage />}
        {activePage === 'docs' && <ResearchDocsPage />}
      </Suspense>
    </TerminalShell>
  );
}

export default App;
