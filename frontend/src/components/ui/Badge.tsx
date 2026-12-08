import type { ReactNode } from 'react';
import { cva, type VariantProps } from 'class-variance-authority';
import { cn } from '@/lib/utils';

const badgeVariants = cva(
  'inline-flex items-center gap-1 rounded border px-2 py-0.5 text-[11px] font-medium tracking-wide uppercase',
  {
    variants: {
      variant: {
        neutral: 'border-volt-border bg-volt-elevated text-volt-muted',
        accent: 'border-volt-accent/30 bg-volt-accent/10 text-volt-accent',
        success: 'border-volt-emerald/30 bg-volt-emerald/10 text-volt-emerald',
        warning: 'border-volt-amber/40 bg-volt-amber/10 text-volt-amber',
        danger: 'border-volt-rose/40 bg-volt-rose/10 text-volt-rose',
      },
    },
    defaultVariants: {
      variant: 'neutral',
    },
  },
);

interface BadgeProps extends VariantProps<typeof badgeVariants> {
  children: ReactNode;
  className?: string;
}

export function Badge({ children, variant, className }: BadgeProps) {
  return <span className={cn(badgeVariants({ variant }), className)}>{children}</span>;
}
