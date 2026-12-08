// The one card every Overview card is drawn in, summary or widget: a header (title, at most a status, the card's menu),
// the body, and one footer line (where it comes from and what was checked, then its one link). Nothing on the Overview
// draws a card of its own, so every card reads the same way.
import { ActionMenu, Item } from '@adobe/react-spectrum';
import type { ReactNode } from 'react';
import { LOCKED_REASON } from '../lib/arrangementView';
import { Spark } from '../home/Spark';
import styles from './OverviewCard.module.css';

export interface MenuAction { key: string; label: string; run: () => void; disabled?: boolean }

interface Props {
  title: string;
  status?: ReactNode; // a chip: Out of date, Writing
  actions: MenuAction[];
  meta: ReactNode; // the footer's left: "From 24 facts · ✓ Checked"
  link?: ReactNode; // the footer's right: the card's one link
  children: ReactNode;
}

export function OverviewCard({ title, status, actions, meta, link, children }: Props) {
  const run = new Map(actions.map((a) => [a.key, a.run]));
  return (
    <section className={styles.card} aria-label={title}>
      <header className={styles.head}>
        <h2 className={styles.title}>{title}</h2>
        {status}
        <ActionMenu isQuiet aria-label={`Actions for ${title}`} align="end" disabledKeys={actions.filter((a) => a.disabled).map((a) => a.key)}
          onAction={(k) => run.get(String(k))?.()}>
          {actions.map((a) => <Item key={a.key}>{a.label}</Item>)}
        </ActionMenu>
      </header>
      <div className={styles.body}>{children}</div>
      <footer className={styles.foot}>
        <span className={styles.meta}>{meta}</span>
        {link}
      </footer>
    </section>
  );
}

/** "✓ Checked", or how many rows or sections were not, as the footer says it. */
export function CheckedText({ unchecked, what }: { unchecked: number; what: string }) {
  if (unchecked === 0) return <span className={styles.ok}>✓ Checked</span>;
  return <span className={styles.warn}>{unchecked} {what}{unchecked > 1 ? 's' : ''} unchecked</span>;
}

/** "Show 3 more rows" under a card's first rows, and "Show fewer" back. */
export function MoreButton({ hidden, open, onToggle }: { hidden: number; open: boolean; onToggle: () => void }) {
  if (hidden <= 0) return null;
  return (
    <button type="button" className={styles.more} aria-expanded={open} onClick={onToggle}>
      {open ? 'Show fewer' : `Show ${hidden} more ${hidden === 1 ? 'row' : 'rows'}`}
    </button>
  );
}

/** The footer's one link, styled the same on every card. */
export const footLink = styles.link;

/** What marks a card the assistant made or picked for this bid. */
export function AddedBadge() {
  return <span className={styles.added} title="Made or picked by the assistant for this bid"><Spark size={11} />Added by the assistant</span>;
}

/** What marks a card the assistant keeps on the Overview: its Hide is off. */
export function LockHint() {
  return <span className={styles.lock} title={LOCKED_REASON}>Always shown</span>;
}

/** The card's menu entry for Hide: off, with the reason in its name, on a card the assistant keeps shown. */
export const hideAction = (run: () => void, locked: boolean): MenuAction =>
  locked ? { key: 'hide', label: 'Hide (always shown on this Overview)', run, disabled: true } : { key: 'hide', label: 'Hide from the Overview', run };
