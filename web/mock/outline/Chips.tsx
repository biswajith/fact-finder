import { useState, type ReactNode } from 'react';
import { cleanTitle, conflictsOf, index, partByKey, placeTitle, short, typeName, type Item } from './data';
import { useO } from './ctx';
import { Spark } from '../assistant/ai';
import s from './outline.module.css';

/** A label chip: R requirement, G pass/fail, C criterion. A click opens the inspector; hover or focus shows the item's words. */
export function LabelChip({ label, hover = true, active }: { label: string; hover?: boolean; active?: boolean }) {
  const { openItem, item } = useO();
  const [side, setSide] = useState({ up: false, right: false });
  const e = index.get(label);
  const place = (ev: { currentTarget: HTMLElement }) => {
    const r = ev.currentTarget.getBoundingClientRect();
    setSide({ up: window.innerHeight - r.bottom < 220, right: window.innerWidth - r.left < 360 });
  };
  const on = active ?? item === label;
  return (
    <span className={s.chipWrap} onMouseEnter={place} onFocus={place}>
      <button type="button" className={s.lbl} aria-label={`Open item ${label}`} aria-pressed={on} data-on={on} onClick={() => openItem(on ? null : label)}>{label}</button>
      {hover && e && (
        <span className={s.hover} role="tooltip" data-up={side.up} data-right={side.right}>
          <b>{label} · {typeName(e.item.list)}</b>
          <span>{short(e.item.text, 190)}</span>
          <small>{whereLine(label)}</small>
        </span>
      )}
    </span>
  );
}

/** "Answered in S15" and so on, in one short line. */
export function whereLine(label: string): string {
  const e = index.get(label);
  if (!e) return '';
  switch (e.place) {
    case 'parts': return `Answered in ${placeTitle(e.main)}`;
    case 'whole': return 'Applies to the whole response';
    case 'sending': return 'Packaging and sending';
    case 'left': return 'Left out';
    case 'none': return 'Needs no response';
    case 'notplaced': return 'Not placed';
    case 'c-not': return 'Not a criterion';
    case 'c-whole': return 'Scored across the whole response';
    default: return `Scored in ${e.item.places.length} part${e.item.places.length === 1 ? '' : 's'}`;
  }
}

export function Chips({ labels, hover = true }: { labels: string[]; hover?: boolean }) {
  return <span className={s.chips}>{labels.map((l) => <LabelChip key={l} label={l} hover={hover} />)}</span>;
}

/** Labels as a plain list: "C3, C9, C10". */
export function LabelList({ labels }: { labels: string[] }) {
  return <span className={s.chips}>{labels.map((l, i) => <span key={l}><LabelChip label={l} />{i < labels.length - 1 ? ',' : ''}</span>)}</span>;
}

export function TypeBadge({ item }: { item: Item }) {
  return <span className={s.typeBadge}>{typeName(item.list)}</span>;
}

export function ConflictMark({ label }: { label: string }) {
  const cs = conflictsOf(label);
  if (!cs.length) return null;
  const t = `${cs.length} open conflict${cs.length > 1 ? 's' : ''}: ${cs.map((c) => c.title).join('; ')}`;
  return <span className={s.conflictMark} title={t} role="img" aria-label={t}><svg width="12" height="12" viewBox="0 0 16 16" fill="currentColor" aria-hidden><path d="M8 1.5l7 12.5H1z" /></svg></span>;
}

export function KindIcon({ kind, size = 14 }: { kind: 'section' | 'form' | 'attachment'; size?: number }) {
  const p = { width: size, height: size, viewBox: '0 0 16 16', fill: 'none', stroke: 'currentColor', strokeWidth: 1.5, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, 'aria-hidden': true };
  if (kind === 'form') return <svg {...p}><rect x="3" y="2" width="10" height="12" rx="2" /><path d="M5.5 6l1 1 2-2M5.5 10.5h5" /></svg>;
  if (kind === 'attachment') return <svg {...p}><path d="M11.5 7.5l-4 4a2.2 2.2 0 01-3.1-3.1l5-5a1.5 1.5 0 012.1 2.1l-5 5a.8.8 0 01-1.1-1.1l4-4" /></svg>;
  return <svg {...p}><path d="M3 4h10M3 8h10M3 12h6" /></svg>;
}

export function Proposed({ title = 'Proposed by the assistant: not asked for by the buyer' }: { title?: string }) {
  return <span className={s.proposed} title={title}><Spark size={12} title={title} /></span>;
}

export function Section({ title, count, children, aside }: { title: string; count?: number; children: ReactNode; aside?: ReactNode }) {
  return (
    <section className={s.block} aria-label={title}>
      <div className={s.blockHead}><h3>{title}</h3>{count !== undefined && <span className={s.count}>{count}</span>}<span className={s.grow} />{aside}</div>
      {children}
    </section>
  );
}

/** Where a place key points: a part, or the whole response; a link that jumps there. */
export function PlaceLink({ k, label }: { k: string; label?: string }) {
  const { goPlace } = useO();
  const p = partByKey(k);
  return <button type="button" className={s.place} aria-label={`Go to ${placeTitle(k)}`} onClick={() => goPlace(k, label)}><b>{k === 'whole' ? 'Whole' : k}</b>{p ? <span>{cleanTitle(p.title)}</span> : k === 'whole' ? <span>response</span> : null}</button>;
}
