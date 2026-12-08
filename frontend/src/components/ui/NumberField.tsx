import { useId, type InputHTMLAttributes } from 'react';
import { cn } from '@/lib/utils';

interface NumberFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label: string;
  unit?: string;
  hint?: string;
}

export function NumberField({
  label,
  unit,
  hint,
  className,
  id,
  name,
  step = 'any',
  ...props
}: NumberFieldProps) {
  const autoId = useId();
  const inputId = id ?? autoId;

  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between">
        <label htmlFor={inputId} className="text-[11px] font-medium text-volt-muted">
          {label}
        </label>
        {unit && (
          <span className="font-mono text-[10px] text-slate-500">{unit}</span>
        )}
      </div>
      <input
        id={inputId}
        name={name ?? inputId}
        type="number"
        step={step}
        className={cn(
          'h-8 w-full rounded border border-volt-border bg-volt-bg px-2.5 font-mono text-xs text-volt-text tabular-nums outline-none transition-colors focus:border-volt-accent',
          className,
        )}
        {...props}
      />
      {hint && <p className="text-[10px] text-slate-500">{hint}</p>}
    </div>
  );
}
