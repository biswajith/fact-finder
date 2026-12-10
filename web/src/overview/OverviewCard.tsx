// The one card every Overview card is drawn in: a header (the title as a fold button, at most a status, the card's menu),
// then either one closed line, or the body and one footer line (where it comes from and what was checked, then its one link). Nothing on the Overview
// draws a card of its own, so every card reads the same way.
import { ActionMenu, Item } from '@adobe/react-spectrum';
import type { ReactNode } from 'react';
import { LOCKED_REASON } from '../lib/arrangementView';
import { Spark } from '../home/Spark';
import styles from './OverviewCard.module.css';

export interface MenuAction { key: string; label: string; name?: string; run: () => void; disabled?: boolean } // `name`: the accessible name when it says more than the label

interface Props {
  id: string;
  title: string;
  open: boolean;
  onToggle: () => void;
  line: string; // what a closed card says: the first sentence of its answer, or its state
  status?: ReactNode; // a chip: Out of date, Writing
  flash?: boolean; // the card the address points at: a calm outline for a moment
  onAsk: () => void; // opens the chat with a message about this card
  actions: MenuAction[];
  meta: ReactNode; // the footer's left: "From 24 facts · ✓ Checked"
  link?: ReactNode; // the footer's right: the card's one link
  children: ReactNode;
}

export function OverviewCard({ id, title, open, onToggle, line, status, flash, onAsk, actions, meta, link, children }: Props) {
  const run = new Map(actions.map((a) => [a.key, a.run]));
  return (
    <section id={`card-${id}`} className={styles.card} aria-labelledby={`fold-${id}`} data-open={open || undefined} data-flash={flash || undefined}>
      <header className={styles.head}>
        <h2 className={styles.title}>
          <button type="button" id={`fold-${id}`} className={styles.fold} aria-expanded={open} aria-controls={`body-${id}`} onClick={onToggle}>
            <span className={styles.chev} aria-hidden>▸</span>{title}
          </button>
        </h2>
        {status}
        <span className={styles.spacer} />
        <button type="button" className={styles.ask} aria-label={`Ask about this card: ${title}`} onClick={onAsk}><Spark size={12} />Ask about this card</button>
        <ActionMenu isQuiet aria-label={`Actions for ${title}`} align="end" disabledKeys={actions.filter((a) => a.disabled).map((a) => a.key)}
          onAction={(k) => run.get(String(k))?.()}>
          {actions.map((a) => <Item key={a.key} aria-label={a.name}>{a.label}</Item>)}
        </ActionMenu>
      </header>
      {open ? (
        <>
          <div id={`body-${id}`} className={styles.body}>{children}</div>
          <footer className={styles.foot}>
            <span className={styles.meta}>{meta}</span>
            {link}
          </footer>
        </>
      ) : <p className={styles.line}>{line}</p>}
    </section>
  );
}

/** "✓ Checked", or how many rows or sections were not, as the footer says it. */
export function CheckedText({ unchecked, what }: { unchecked: number; what: string }) {
  if (unchecked === 0) return <span className={styles.ok}>✓ Checked</span>;
  return <span className={styles.warn}>{unchecked} {what}{unchecked > 1 ? 's' : ''} unchecked</span>;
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
