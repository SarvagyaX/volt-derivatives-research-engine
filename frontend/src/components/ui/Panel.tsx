import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

interface PanelProps {
  title?: string;
  subtitle?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Panel({ title, subtitle, actions, children, className }: PanelProps) {
  return (
    <section
      className={cn(
        'rounded-lg border border-volt-border bg-volt-panel p-4 shadow-sm',
        className,
      )}
    >
      {(title || actions) && (
        <header className="mb-3 flex flex-wrap items-start justify-between gap-2 border-b border-volt-border/70 pb-2.5">
          <div>
            {title && (
              <h2 className="text-sm font-semibold tracking-tight text-volt-text">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="mt-0.5 text-xs text-volt-muted">{subtitle}</p>
            )}
          </div>
          {actions && <div className="flex items-center gap-2">{actions}</div>}
        </header>
      )}
      {children}
    </section>
  );
}
