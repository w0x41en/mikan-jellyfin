import type { ReactNode } from 'react';

type Tone = 'good' | 'warn' | 'bad' | 'neutral' | 'info';

interface StatusPillProps {
  tone?: Tone;
  children: ReactNode;
}

export function StatusPill({ tone = 'neutral', children }: StatusPillProps) {
  return <span className={`status-pill status-pill--${tone}`}>{children}</span>;
}
