// One item as a line: its label, its words on one line (a click opens the full text, what to say and the reason), and what is known of it.
import { useState, type ReactNode } from 'react';
import { placeTitle } from '../lib/outlinePageView';
import type { OutlineItem } from '../api/types';
import { ConflictMark, LabelLink } from './Chips';
import { useO } from './ctx';
import styles from './outline.module.css';

function Guidance() {
  return <span className={styles.hint} title="Has guidance on what to say" role="img" aria-label="has guidance">✎</span>;
}

/** What opens under an item: what to say (or that there is nothing to write), why it is where it is, and where it is answered. */
function Detail({ item, showWhere }: { item: OutlineItem; showWhere?: boolean }) {
  const { o } = useO();
  return (
    <div className={styles.itemOpen}>
      {item.nothing_to_write ? <p><b>Nothing to write.</b> {item.say}</p> : item.say ? <p><b>What to say</b> {item.say}</p> : null}
      {item.reason && <p>Reason: {item.reason}</p>}
      {showWhere && item.places.length > 0 && <p>In: {item.places.map((k) => placeTitle(k, o)).join(' · ')}</p>}
    </div>
  );
}

export function ItemRow({ item, showWhere, extra, children }: { item: OutlineItem; showWhere?: boolean; extra?: ReactNode; children?: ReactNode }) {
  const { flash } = useO();
  const [open, setOpen] = useState(false);
  return (
    <div className={styles.itemRow} data-item={item.label} data-flash={flash === item.label}>
      <div className={styles.itemLine}>
        <LabelLink label={item.label} />
        <button type="button" className={styles.itemText} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full text of ${item.label}`} onClick={() => setOpen(!open)}>
          <span className={open ? undefined : styles.clamp}>{item.text}</span>
        </button>
        {!open && item.say && !item.nothing_to_write && <Guidance />}
        {item.list === 'gate' && <span className={styles.typeBadge}>Pass/fail</span>}
        {item.same_as && <span className={styles.note}>same as {item.same_as}</span>}
        <ConflictMark label={item.label} />
        {extra}
      </div>
      {open && <Detail item={item} showWhere={showWhere} />}
      {children}
    </div>
  );
}

/** A list of item lines. */
export function ItemList({ items, label, showWhere }: { items: OutlineItem[]; label?: string; showWhere?: boolean }) {
  return <ul className={styles.items} aria-label={label}>{items.map((i) => <li key={i.label}><ItemRow item={i} showWhere={showWhere} /></li>)}</ul>;
}
