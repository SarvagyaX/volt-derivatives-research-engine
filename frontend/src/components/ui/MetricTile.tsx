import { cn } from '@/lib/utils';

interface MetricTileProps {
  label: string;
  value: string;
  sublabel?: string;
  tone?: 'default' | 'accent' | 'positive' | 'negative' | 'warning';
}

const toneClass: Record<NonNullable<MetricTileProps['tone']>, string> = {
  default: 'text-volt-text',
  accent: 'text-volt-accent',
  positive: 'text-volt-emerald',
  negative: 'text-volt-rose',
  warning: 'text-volt-amber',
};

export function MetricTile({
  label,
  value,
  sublabel,
  tone = 'default',
}: MetricTileProps) {
  return (
    <div className="rounded-md border border-volt-border/80 bg-volt-bg/70 px-3 py-2.5">
      <div className="text-[11px] font-medium text-volt-muted">{label}</div>
      <div className={cn('mt-1 font-mono text-lg font-semibold tabular-nums', toneClass[tone])}>
        {value}
      </div>
      {sublabel && (
        <div title={sublabel} className="mt-0.5 truncate text-[11px] text-slate-500">
          {sublabel}
        </div>
      )}
    </div>
  );
}
