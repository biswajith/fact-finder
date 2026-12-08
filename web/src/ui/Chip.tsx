import type { ReactNode } from 'react';
import { levelTitle } from '../lib/factExtras';
import styles from './Chip.module.css';

export type Tone = 'neutral' | 'accent' | 'ok' | 'warn' | 'bad' | 'info' | 'internal';

export function Chip({ tone = 'neutral', children, title }: { tone?: Tone; children: ReactNode; title?: string }) {
  return <span className={`${styles.chip} ${styles[tone]}`} title={title}>{children}</span>;
}

export function LevelChip({ level }: { level: number | null | undefined }) {
  if (!level) return null;
  return <Chip tone={level === 1 ? 'accent' : level === 4 ? 'internal' : 'info'} title={levelTitle(level)}>L{level}</Chip>;
}

const STATUS: Record<string, { label: string; tone: Tone }> = {
  conflict: { label: 'Conflict', tone: 'bad' },
  needs_review: { label: 'Needs review', tone: 'warn' },
  tentative: { label: 'Tentative', tone: 'warn' },
  auto_resolved: { label: 'Settled by rule', tone: 'ok' },
  open: { label: 'Open', tone: 'bad' },
  resolved: { label: 'Resolved', tone: 'ok' },
  decided: { label: 'Set by you', tone: 'info' },
  under_review: { label: 'Under review', tone: 'warn' }, // a document read after the team's change gives another value
  several: { label: 'Several values', tone: 'neutral' }, // one buyer document gives the key a value per thing it names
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
