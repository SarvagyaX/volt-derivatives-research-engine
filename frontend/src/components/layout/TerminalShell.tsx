import { useState, type ReactNode } from 'react';
import {
  Activity,
  BarChart3,
  BookOpen,
  Box,
  Calculator,
  Compass,
  Cpu,
  Database,
  FlaskConical,
  GitBranch,
  Grid3X3,
  Gauge,
  Layers,
  Menu,
  Radar,
  ShieldAlert,
  TrendingUp,
  Waves,
  X,
} from 'lucide-react';
import { motion } from 'motion/react';
import { Badge } from '@/components/ui/Badge';
import { cn } from '@/lib/utils';

export type PageId =
  | 'overview'
  | 'pricing'
  | 'greeks'
  | 'implied-vol'
  | 'strategies'
  | 'volatility'
  | 'iv-surface'
  | 'heston'
  | 'datasets'
  | 'monte-carlo'
  | 'american'
  | 'pde'
  | 'benchmarks'
  | 'portfolio'
  | 'var-es'
  | 'experiments'
  | 'docs';

interface NavItem {
  id: PageId;
  label: string;
  shortDesc: string;
  group: string;
  icon: typeof Compass;
}

const NAV_ITEMS: NavItem[] = [
  { id: 'overview', label: 'Overview', shortDesc: 'Engine & History', group: 'Core Valuation', icon: Compass },
  { id: 'pricing', label: 'Pricing Lab', shortDesc: 'BSM & CRR Tree', group: 'Core Valuation', icon: Calculator },
  { id: 'greeks', label: 'Greeks Lab', shortDesc: 'Sensitivities', group: 'Core Valuation', icon: Activity },
  { id: 'implied-vol', label: 'Implied Vol Lab', shortDesc: 'Newton & Brent', group: 'Core Valuation', icon: Radar },
  { id: 'strategies', label: 'Strategy Lab', shortDesc: 'Multi-Leg P/L', group: 'Volatility & Surface', icon: Layers },
  { id: 'volatility', label: 'Volatility Lab', shortDesc: 'CSV & Realized Vol', group: 'Volatility & Surface', icon: GitBranch },
  { id: 'iv-surface', label: 'IV Surface Lab', shortDesc: '3D, SVI & SSVI', group: 'Volatility & Surface', icon: Box },
  { id: 'heston', label: 'Heston SV Lab', shortDesc: 'CF, MC & Calibrate', group: 'Volatility & Surface', icon: Waves },
  { id: 'datasets', label: 'Dataset Manager', shortDesc: 'Multi-Asset Chains', group: 'Volatility & Surface', icon: Database },
  { id: 'monte-carlo', label: 'Monte Carlo Lab', shortDesc: 'Variance Reduction', group: 'Numerical Solvers', icon: Cpu },
  { id: 'american', label: 'American Options', shortDesc: 'Longstaff-Schwartz', group: 'Numerical Solvers', icon: TrendingUp },
  { id: 'pde', label: 'PDE Pricing Lab', shortDesc: 'Crank-Nicolson', group: 'Numerical Solvers', icon: Grid3X3 },
  { id: 'benchmarks', label: 'Benchmark Lab', shortDesc: 'Cross-Model Suite', group: 'Numerical Solvers', icon: Gauge },
  { id: 'portfolio', label: 'Portfolio Risk Lab', shortDesc: 'Greeks & Scenarios', group: 'Risk & Research', icon: BarChart3 },
  { id: 'var-es', label: 'VaR & ES Lab', shortDesc: 'Tail Risk & Backtest', group: 'Risk & Research', icon: ShieldAlert },
  { id: 'experiments', label: 'Experiments', shortDesc: 'Registry & Compare', group: 'Risk & Research', icon: FlaskConical },
  { id: 'docs', label: 'Research & Docs', shortDesc: 'Math & API', group: 'Risk & Research', icon: BookOpen },
];

const GROUPS = ['Core Valuation', 'Volatility & Surface', 'Numerical Solvers', 'Risk & Research'];

interface TerminalShellProps {
  activePage: PageId;
  onNavigate: (page: PageId) => void;
  engineStatus: 'operational' | 'offline' | 'checking';
  version?: string;
  children: ReactNode;
}

export function TerminalShell({
  activePage,
  onNavigate,
  engineStatus,
  version = '1.0.0',
  children,
}: TerminalShellProps) {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const activeItem = NAV_ITEMS.find((n) => n.id === activePage) ?? NAV_ITEMS[0];

  const handleSelect = (id: PageId) => {
    onNavigate(id);
    setMobileMenuOpen(false);
  };

  const renderNavGroups = () => (
    <div className="space-y-3">
      {GROUPS.map((groupName) => (
        <div key={groupName}>
          <div className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
            {groupName}
          </div>
          <div className="space-y-0.5">
            {NAV_ITEMS.filter((item) => item.group === groupName).map((item) => {
              const Icon = item.icon;
              const active = item.id === activePage;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleSelect(item.id)}
                  className={cn(
                    'flex w-full items-center gap-2.5 rounded-md px-2.5 py-1.5 text-left transition-colors',
                    active
                      ? 'border border-volt-accent/30 bg-volt-elevated text-volt-text'
                      : 'border border-transparent text-volt-muted hover:bg-volt-elevated/60 hover:text-volt-text',
                  )}
                >
                  <Icon
                    className={cn(
                      'h-3.5 w-3.5 shrink-0',
                      active ? 'text-volt-accent' : 'text-slate-500',
                    )}
                  />
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium">{item.label}</div>
                    <div className="truncate text-[10px] text-slate-500">{item.shortDesc}</div>
                  </div>
                </button>
              );
            })}
          </div>
        </div>
      ))}
    </div>
  );

  return (
    <div className="flex min-h-screen bg-volt-bg text-volt-text">
      <aside className="hidden w-60 shrink-0 flex-col border-r border-volt-border bg-volt-panel lg:flex">
        <div className="border-b border-volt-border px-4 py-3.5">
          <div className="flex items-center justify-between">
            <span className="font-mono text-base font-bold tracking-widest text-volt-text">
              VOLT
            </span>
            <Badge variant="accent">v{version}</Badge>
          </div>
          <p className="mt-1 text-[11px] text-volt-muted">
            Derivatives &amp; Volatility Research
          </p>
        </div>

        <nav aria-label="Primary Navigation" className="flex-1 overflow-y-auto p-2">
          {renderNavGroups()}
        </nav>

        <div className="border-t border-volt-border p-3 text-[11px] text-volt-muted">
          <div className="flex items-center justify-between">
            <span>API Engine</span>
            <span
              className={cn(
                'inline-flex items-center gap-1.5 font-mono text-[11px]',
                engineStatus === 'operational'
                  ? 'text-volt-emerald'
                  : engineStatus === 'offline'
                    ? 'text-volt-rose'
                    : 'text-volt-amber',
              )}
            >
              <span
                className={cn(
                  'h-1.5 w-1.5 rounded-full',
                  engineStatus === 'operational'
                    ? 'bg-volt-emerald'
                    : engineStatus === 'offline'
                      ? 'bg-volt-rose'
                      : 'bg-volt-amber',
                )}
              />
              {engineStatus}
            </span>
          </div>
          <div className="mt-1 font-mono text-[10px] text-slate-500">
            v{version} • Quantitative Terminal
          </div>
        </div>
      </aside>

      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/70" onClick={() => setMobileMenuOpen(false)} />
          <aside className="relative z-10 flex w-64 flex-col overflow-y-auto border-r border-volt-border bg-volt-panel p-3">
            <div className="mb-3 flex items-center justify-between border-b border-volt-border pb-3">
              <span className="font-mono text-sm font-bold tracking-widest">VOLT</span>
              <button
                type="button"
                aria-label="Close navigation"
                onClick={() => setMobileMenuOpen(false)}
                className="rounded p-1 text-volt-muted hover:text-volt-text"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <nav>{renderNavGroups()}</nav>
          </aside>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex h-12 items-center justify-between border-b border-volt-border bg-volt-bg/95 px-4 backdrop-blur">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open navigation"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded border border-volt-border p-1.5 text-volt-muted hover:text-volt-text lg:hidden"
            >
              <Menu className="h-4 w-4" />
            </button>
            <h1 className="text-sm font-semibold text-volt-text">{activeItem.label}</h1>
          </div>

          <div className="flex items-center gap-2">
            <Badge variant="neutral">No Live Market Feed</Badge>
            <a
              href={`${(import.meta.env.VITE_API_BASE_URL || '').replace(/\/api\/v1\/?$/, '')}/docs`}
              target="_blank"
              rel="noreferrer"
              className="hidden rounded border border-volt-border px-2.5 py-1 font-mono text-[11px] text-volt-muted transition-colors hover:border-volt-accent/50 hover:text-volt-accent sm:inline-block"
            >
              Swagger API
            </a>
          </div>
        </header>

        <main className="flex-1 p-4 md:p-5">
          <motion.div
            key={activePage}
            initial={{ opacity: 0, y: 6 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.16, ease: 'easeOut' }}
            className="mx-auto max-w-7xl space-y-4"
          >
            {children}
          </motion.div>
        </main>
      </div>
    </div>
  );
}
