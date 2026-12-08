import { cn } from '@/lib/utils';

export interface SegmentOption<T extends string> {
  value: T;
  label: string;
}

interface SegmentedControlProps<T extends string> {
  label?: string;
  value: T;
  options: SegmentOption<T>[];
  onChange: (value: T) => void;
  className?: string;
}

export function SegmentedControl<T extends string>({
  label,
  value,
  options,
  onChange,
  className,
}: SegmentedControlProps<T>) {
  return (
    <div className={cn('space-y-1', className)}>
      {label && (
        <span className="block text-[11px] font-medium text-volt-muted">{label}</span>
      )}
      <div className="inline-flex w-full rounded border border-volt-border bg-volt-bg p-0.5">
        {options.map((opt) => {
          const active = opt.value === value;
          return (
            <button
              key={opt.value}
              type="button"
              onClick={() => onChange(opt.value)}
              className={cn(
                'flex-1 rounded px-2.5 py-1 text-xs font-medium transition-colors',
                active
                  ? 'bg-volt-elevated text-volt-accent shadow-sm'
                  : 'text-volt-muted hover:text-volt-text',
              )}
            >
              {opt.label}
            </button>
          );
        })}
      </div>
    </div>
  );
}
