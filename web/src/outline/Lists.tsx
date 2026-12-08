// The views outside the parts: the whole response, packaging and sending, and what was left out or is not a criterion.
import type { ReactNode } from 'react';
import type { OutlineItem } from '../api/types';
import { cleanTitle, dueLine, KIND_NAME, LEFT_TABS, type LeftTab } from '../lib/outlinePageView';
import { Section } from './Chips';
import { useO } from './ctx';
import { ItemList, ItemRow } from './ItemRow';
import styles from './outline.module.css';

function Plain({ title, sub, children }: { title: string; sub?: string; children: ReactNode }) {
  return <article aria-label={title}><h2 className={styles.viewTitle}>{title}</h2>{sub && <p className={styles.viewSub}>{sub}</p>}{children}</article>;
}

export function WholeView() {
  const { o } = useO();
  return (
    <Plain title="Whole response" sub="Items that apply to the response as a whole, and criteria scored across all of it. They belong to no single part.">
      <Section title="Applies to the whole response" count={o.whole.length}>{o.whole.length ? <ItemList items={o.whole} /> : <p className={styles.muted}>Nothing applies to the whole response.</p>}</Section>
      <Section title="Scored across the whole response" count={o.whole_criteria.length}>{o.whole_criteria.length ? <ItemList items={o.whole_criteria} /> : <p className={styles.muted}>No criterion is scored across the whole response.</p>}</Section>
    </Plain>
  );
}

/** The forms and attachments the buyer wants returned, each with what it is for and a link to its part. */
function Returned() {
  const { o, go } = useO();
  const parts = o.parts.filter((p) => p.kind !== 'section' || p.returned_as.length > 0);
  return (
    <Section title="Forms and attachments to return" count={parts.length}>
      <ul className={styles.plainList}>
        {parts.map((p) => (
          <li key={p.key} className={styles.retRow}>
            <div className={styles.retBody}>
              <div className={styles.retTitle}><b>{p.key}</b> {cleanTitle(p.title)}<span className={styles.note}>{KIND_NAME[p.kind] ?? p.kind}</span></div>
              {p.returned_as.length > 0 ? p.returned_as.map((r) => <p key={r.name} className={styles.meta}><b>{r.name}.</b> {r.purpose}</p>) : <p className={styles.muted}>{p.purpose || 'The buyer names no file for it.'}</p>}
              {p.limit && <p className={styles.muted}>Limit: {p.limit}</p>}
            </div>
            <button type="button" className={styles.linkBtn} onClick={() => go({ t: 'part', key: p.key })} aria-label={`Open ${cleanTitle(p.title)}`}>Open</button>
          </li>
        ))}
      </ul>
    </Section>
  );
}

export function SendingView() {
  const { o } = useO();
  return (
    <Plain title="Packaging and sending" sub="How the response goes to the buyer, and everything the buyer wants returned.">
      {o.due && <section className={styles.dueCard} aria-label="Due"><b>{dueLine(o.due)}</b></section>}
      <Section title="Sending" count={o.sending.length}>{o.sending.length ? <ItemList items={o.sending} showWhere /> : <p className={styles.muted}>No sending item.</p>}</Section>
      <Returned />
    </Plain>
  );
}

const ITEMS: Record<LeftTab, 'left_out' | 'no_response' | 'not_criteria' | 'not_placed'> = { left: 'left_out', none: 'no_response', not: 'not_criteria', placed: 'not_placed' };

export function LeftView({ tab }: { tab: LeftTab }) {
  const { o, go } = useO();
  const now = LEFT_TABS.find((x) => x.key === tab) ?? LEFT_TABS[0];
  const items = o[ITEMS[now.key]];
  return (
    <Plain title="Left out and not criteria" sub="Everything that is not in a part, with the reason it is not.">
      <div className={styles.tabs} role="tablist" aria-label="Lists">
        {LEFT_TABS.map((x) => <button key={x.key} type="button" role="tab" aria-selected={x.key === now.key} onClick={() => go({ t: 'left', tab: x.key })}>{x.label}<span className={styles.count}>{o[ITEMS[x.key]].length}</span></button>)}
      </div>
      <p className={styles.muted}>{now.why}</p>
      {items.length === 0 && <p className={styles.empty}>Nothing here.</p>}
      <ul className={styles.items} aria-label={now.label}>
        {items.map((i) => <li key={i.label}><ReasonRow item={i} /></li>)}
      </ul>
    </Plain>
  );
}


/** An item with its reason shown on the line below, so the list reads as "this, and why". */
function ReasonRow({ item }: { item: OutlineItem }) {
  return <ItemRow item={item}>{item.reason && <p className={styles.reasonLine}>{item.reason}</p>}</ItemRow>;
}
