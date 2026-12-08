// The small pieces every view shares: label links, place links, marks, and a text that opens to its full length.
import { useState, type ReactNode } from 'react';
import { conflictText, short, typeName, whereLine, placeTitle, type Entry } from '../lib/outlinePageView';
import { useO } from './ctx';
import styles from './outline.module.css';

/** A label as a link: small monospace text with a dotted underline; a click opens the item's drawer, hover or focus shows its words. */
export function LabelLink({ label, hover = true }: { label: string; hover?: boolean }) {
  const { openItem, item, index, o } = useO();
  const [side, setSide] = useState({ up: false, right: false });
  const e = index.get(label);
  const place = (ev: { currentTarget: HTMLElement }) => {
    const r = ev.currentTarget.getBoundingClientRect();
    setSide({ up: window.innerHeight - r.bottom < 220, right: window.innerWidth - r.left < 360 });
  };
  const on = item === label;
  return (
    <span className={styles.chipWrap} onMouseEnter={place} onFocus={place}>
      <button type="button" className={styles.lbl} aria-label={`Open item ${label}`} aria-pressed={on} data-on={on} onClick={() => openItem(on ? null : label)}>{label}</button>
      {hover && e && <Tip label={label} e={e} up={side.up} right={side.right} parts={o} />}
    </span>
  );
}

function Tip({ label, e, up, right, parts }: { label: string; e: Entry; up: boolean; right: boolean; parts: Parameters<typeof whereLine>[1] }) {
  return (
    <span className={styles.hover} role="tooltip" data-up={up} data-right={right}>
      <b>{label} · {typeName(e.item.list)}</b>
      <span>{short(e.item.text, 190)}</span>
      <small>{whereLine(e, parts)}</small>
    </span>
  );
}

export function LabelLinks({ labels }: { labels: string[] }) {
  return <span className={styles.chips}>{labels.map((l) => <LabelLink key={l} label={l} />)}</span>;
}

/** Where a place key points (a part, the whole response, a volume): a link that goes there and flashes the row of `label`. */
export function PlaceLink({ k, label }: { k: string; label?: string }) {
  const { goPlace, o } = useO();
  const title = placeTitle(k, o);
  return (
    <button type="button" className={styles.place} aria-label={`Go to ${title}`} onClick={() => goPlace(k, label)}>
      <b>{k === 'whole' ? 'Whole' : k}</b><span>{title}</span>
    </button>
  );
}

export function ConflictMark({ label }: { label: string }) {
  const { o, conflicted } = useO();
  if (!conflicted.has(label)) return null;
  const cs = o.conflicts.filter((c) => c.labels.includes(label));
  const t = `${cs.length} open conflict${cs.length > 1 ? 's' : ''}: ${cs.map(conflictText).join('; ')}`;
  return <span className={styles.conflictMark} title={t} role="img" aria-label={t}><svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden><path d="M8 1.5l7 12.5H1z" /></svg></span>;
}

/** The mark of a part the assistant proposed and the buyer's documents do not name. */
export const Proposed = () => <span className={styles.proposedMark} title="Proposed by the assistant: not asked for by the buyer" role="img" aria-label="proposed by the assistant">✦</span>;

/** A titled block with the number of things in it. */
export function Section({ title, count, children, aside }: { title: string; count?: number; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className={styles.block} aria-label={title}>
      <div className={styles.blockHead}><h3>{title}</h3>{count !== undefined && <span className={styles.count}>{count}</span>}<span className={styles.grow} />{aside}</div>
      {children}
    </section>
  );
}

/** A long text cut to about `n` characters, with a "more" that opens all of it. */
export function More({ text, n = 110 }: { text: string; n?: number }) {
  const [open, setOpen] = useState(false);
  if (text.length <= n) return <>{text}</>;
  return <>{open ? text : short(text, n)} <button type="button" className={styles.moreBtn} aria-expanded={open} onClick={() => setOpen(!open)}>{open ? 'less' : 'more'}</button></>;
}

/** A line of a labelled fact, left out when it has nothing to say. */
export function Meta({ label, children, warn }: { label: string; children: ReactNode; warn?: boolean }) {
  if (!children) return null;
  return <p className={styles.meta} data-warn={warn || undefined}><b>{label}</b> {children}</p>;
}
