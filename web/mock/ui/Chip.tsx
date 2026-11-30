import type { ReactNode } from 'react';
import styles from './Chip.module.css';

export type Tone = 'neutral' | 'accent' | 'ok' | 'warn' | 'bad' | 'info' | 'internal';

export function Chip({ tone = 'neutral', children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return <span className={`${styles.chip} ${styles[tone]}`} title={title}>{children}</span>;
}

const LEVELS: Record<number, string> = {
  1: 'Level 1: a buyer document (the RFP or an addendum). It decides.',
  2: 'Level 2: what the buyer said on a call.',
  3: 'Level 3: a team member speaking.',
  4: 'Level 4: our own notes. Never beats the buyer.',
};

export function LevelChip({ level }: { level: number | null | undefined }) {
  if (!level) return null;
  return <Chip tone={level === 1 ? 'accent' : level === 4 ? 'internal' : 'info'} title={LEVELS[level]}>L{level}</Chip>;
}

export function StatusChip({ status }: { status: string }) {
  if (!status || status === 'valid') return null;
  const label: Record<string, string> = { conflict: 'Conflict', needs_review: 'Needs review', tentative: 'Tentative', auto_resolved: 'Settled by rule', open: 'Open', resolved: 'Resolved' };
  const tone: Record<string, Tone> = { conflict: 'bad', needs_review: 'warn', tentative: 'warn', auto_resolved: 'ok', open: 'bad', resolved: 'ok' };
  return <Chip tone={tone[status] ?? 'neutral'}>{label[status] ?? status}</Chip>;
}
