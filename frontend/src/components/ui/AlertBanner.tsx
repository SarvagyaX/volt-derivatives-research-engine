import { AlertTriangle, Info, XCircle } from 'lucide-react';
import { cn } from '@/lib/utils';

interface AlertBannerProps {
  variant: 'error' | 'warning' | 'info';
  title: string;
  message: string;
  className?: string;
}

export function AlertBanner({ variant, title, message, className }: AlertBannerProps) {
  const styles = {
    error: 'border-volt-rose/40 bg-volt-rose/10 text-rose-200',
    warning: 'border-volt-amber/40 bg-volt-amber/10 text-amber-200',
    info: 'border-volt-accent/30 bg-volt-accent/10 text-sky-200',
  }[variant];

  const Icon = variant === 'error' ? XCircle : variant === 'warning' ? AlertTriangle : Info;

  return (
    <div
      role={variant === 'error' ? 'alert' : 'status'}
      className={cn('flex items-start gap-2.5 rounded-md border px-3 py-2.5 text-xs', styles, className)}
    >
      <Icon className="mt-0.5 h-4 w-4 shrink-0" />
      <div>
        <div className="font-semibold">{title}</div>
        <div className="mt-0.5 opacity-90">{message}</div>
      </div>
    </div>
  );
}
