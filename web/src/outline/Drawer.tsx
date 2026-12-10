// The drawer of one item, over the right pane: its full text, type, main place and every mention, why it is where it is, the
// conflicts it is in, the facts it comes from, and a way to ask the assistant about it. Esc closes it.
import { useEffect, useRef } from 'react';
import { Link } from 'react-router';
import { factsLink } from '../lib/factsView';
import { conflictLink } from '../lib/outlineView';
import { conflictText, typeName, whereLine, type Entry } from '../lib/outlinePageView';
import { useRestoreFocus } from '../ui/useRestoreFocus';
import { PlaceLink } from './Chips';
import { useO } from './ctx';
import styles from './outline.module.css';

function Facts({ label, ids }: { label: string; ids: string[] }) {
  const { bid } = useO();
  if (!ids.length) return <>No fact is linked.</>;
  const n = ids.length;
  return <>{ids.map((id, i) => <span key={id}><Link to={factsLink(bid, { fact: id })} aria-label={n === 1 ? `${label}: open the fact` : `${label}: open fact ${i + 1} of ${n}`}>{n === 1 ? 'Open the fact' : `Open fact ${i + 1}`}</Link>{' '}</span>)}</>;
}

function Where({ e }: { e: Entry }) {
  const mentions = e.also;
  return (
    <>
      {e.main && <><dt>Main place</dt><dd><PlaceLink k={e.main} label={e.item.label} /></dd></>}
      {mentions.length > 0 && <><dt>{e.place === 'c-parts' ? 'Scored in' : 'Also mentioned in'}</dt><dd className={styles.placeList}>{mentions.map((k) => <PlaceLink key={k} k={k} label={e.item.label} />)}</dd></>}
    </>
  );
}

function Detail({ e }: { e: Entry }) {
  const { o, bid, openItem, askAbout, conflicted } = useO();
  const it = e.item;
  const cs = conflicted.has(it.label) ? o.conflicts.filter((c) => c.labels.includes(it.label)) : [];
  return (
    <>
      <div className={styles.drawerTop}>
        <span className={styles.drawerLabel}>{it.label}</span><span className={styles.typeBadge}>{typeName(it.list)}</span><span className={styles.grow} />
        <button type="button" className={styles.close} onClick={() => openItem(null)} aria-label="Close the item">✕</button>
      </div>
      <p className={styles.drawerText}>{it.text}</p>
      {it.same_as && <p className={styles.muted}>Same as <button type="button" className={styles.linkBtn} onClick={() => openItem(it.same_as)}>{it.same_as}</button></p>}
      <dl className={styles.dl}>
        <dt>Status</dt><dd>{whereLine(e, o)}{it.status ? ` (${it.status})` : ''}</dd>
        {it.reason && <><dt>Reason</dt><dd>{it.reason}</dd></>}
        {(it.say || it.nothing_to_write) && <><dt>{it.nothing_to_write ? 'Nothing to write' : 'What to say'}</dt><dd>{it.say || 'Nothing to write for this item.'}</dd></>}
        <Where e={e} />
        {cs.length > 0 && <><dt>Conflicts</dt><dd>{cs.map((c) => <div key={c.id}><p>{conflictText(c)}</p><Link to={conflictLink(bid, c.id)}>Open in Conflicts</Link></div>)}</dd></>}
        <dt>Comes from</dt><dd><Facts label={it.label} ids={it.fact_ids} /></dd>
      </dl>
      <button type="button" className={styles.askBtn} onClick={() => askAbout(it.label)} aria-label={`Ask about item ${it.label}`}>Ask about this item</button>
    </>
  );
}

export function Drawer() {
  const { item, openItem, index } = useO();
  const box = useRef<HTMLElement>(null);
  useRestoreFocus(item !== null);
  useEffect(() => {
    if (!item) return;
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') openItem(null); };
    document.addEventListener('keydown', key);
    box.current?.focus();
    return () => document.removeEventListener('keydown', key);
  }, [item, openItem]);
  const e = item ? index.get(item) : undefined;
  if (!item || !e) return null;
  return <aside className={styles.drawer} ref={box} tabIndex={-1} role="dialog" aria-label={`Item ${item}`}><Detail e={e} /></aside>;
}
