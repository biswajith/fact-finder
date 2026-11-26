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

const STATUS: Record<string, { label: string; tone: Tone }> = {
  conflict: { label: 'Conflict', tone: 'bad' },
  needs_review: { label: 'Needs review', tone: 'warn' },
  tentative: { label: 'Tentative', tone: 'warn' },
  auto_resolved: { label: 'Settled by rule', tone: 'ok' },
  open: { label: 'Open', tone: 'bad' },
  resolved: { label: 'Resolved', tone: 'ok' },
  decided: { label: 'Set by you', tone: 'info' },
};

/** A status other than "valid" as a chip; a fact or value with nothing to say shows nothing. */
export function StatusChip({ status }: { status: string }) {
  if (!status || status === 'valid') return null;
  const s = STATUS[status];
  return <Chip tone={s?.tone ?? 'neutral'}>{s?.label ?? status}</Chip>;
}

const FLAG_TONE: Record<string, Tone> = { risk: 'bad', mandatory: 'warn' };

/** A fact's flags as chips; the post-award flag is shown by "After award" instead, so `skip` leaves it out. */
export function FlagChips({ flags, skip = [] }: { flags: string[]; skip?: string[] }) {
  return <>{flags.filter((f) => !skip.includes(f)).map((f) => <Chip key={f} tone={FLAG_TONE[f] ?? 'neutral'}>{f}</Chip>)}</>;
}
