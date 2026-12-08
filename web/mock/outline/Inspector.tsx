import { useEffect, useRef } from 'react';
import { Link } from '../router';
import { Cite, Spark } from '../assistant/ai';
import { PlaceLink, TypeBadge, whereLine } from './Chips';
import { useO } from './ctx';
import { conflictsOf, index } from './data';
import s from './outline.module.css';

function ItemDetail({ label }: { label: string }) {
  const { openItem, askAbout } = useO();
  const e = index.get(label);
  if (!e) return null;
  const it = e.item;
  const cs = conflictsOf(label);
  const mentions = it.places.filter((k) => k !== e.main);
  const label2 = e.place === 'c-parts' ? 'Scored in' : 'Also mentioned in';
  return (
    <>
      <div className={s.drawerTop}><span className={s.drawerLabel}>{label}</span><TypeBadge item={it} /><span className={s.grow} /><button type="button" className={s.close} onClick={() => openItem(null)} aria-label="Close the item">✕</button></div>
      <p className={s.drawerText}>{it.text}</p>
      {it.same_as && <p className={s.muted}>Same as <button type="button" className={s.linkBtn} onClick={() => openItem(it.same_as)}>{it.same_as}</button></p>}
      <dl className={s.dl}>
        <dt>Status</dt><dd>{whereLine(label)}{it.status ? ` (${it.status})` : ''}</dd>
        {it.reason && <><dt>Reason</dt><dd>{it.reason}</dd></>}
        {(it.say || it.nothing_to_write) && <><dt>{it.nothing_to_write ? 'Nothing to write' : 'What to say'}</dt><dd>{it.say || 'Nothing to write for this item.'}</dd></>}
        {e.main && <><dt>Main place</dt><dd><PlaceLink k={e.main} label={label} /></dd></>}
        {mentions.length > 0 && <><dt>{label2}</dt><dd className={s.placeList}>{mentions.map((k) => <PlaceLink key={k} k={k} label={label} />)}</dd></>}
        {cs.length > 0 && <><dt>Conflicts</dt><dd>{cs.map((c) => <div key={c.id} className={s.inspConflict}><p>{c.title}</p><Link to={`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`} className={s.linkBtn}>Open in Conflicts</Link></div>)}</dd></>}
        <dt>Comes from</dt><dd>{it.fact_ids.length ? it.fact_ids.map((f) => <span key={f} className={s.factRow}><Cite fact={f} label={f} /><Link to={`/bids/durham/facts?fact=${f}`} className={s.linkBtn}>Open fact</Link></span>) : 'No fact is linked.'}</dd>
      </dl>
      <button type="button" className={s.askBtn} onClick={() => askAbout(label)} aria-label={`Ask about item ${label}`}><Spark size={13} />Ask about this item</button>
      {e.place === 'c-parts' && <p className={s.muted}>Scored in {it.places.length} parts: open one to see it in context.</p>}
    </>
  );
}

/** A drawer over the right pane for one item. Closes on Esc or the ✕. */
export function Inspector() {
  const { item, openItem } = useO();
  const box = useRef<HTMLElement>(null);
  useEffect(() => {
    if (!item) return;
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') openItem(null); };
    document.addEventListener('keydown', key);
    return () => document.removeEventListener('keydown', key);
  }, [item, openItem]);
  useEffect(() => { if (item) box.current?.scrollTo({ top: 0 }); }, [item]);
  if (!item) return null;
  return <aside className={s.drawer} ref={box} role="dialog" aria-label={`Item ${item}`}><ItemDetail label={item} /></aside>;
}
