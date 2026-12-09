// A part as a writer's brief: what it is, how it is split, what it must show, the items answered here (in groups when split), the ones only mentioned, its risks.
import { useState } from 'react';
import type { OutlineItem } from '../api/types';
import { addsToTitle, cleanTitle, conflictText, partTop, type View } from '../lib/outlinePageView';
import type { LivePart } from '../lib/outlineLive';
import { restId, splitLine, splitOf, subsWord, wholeId, type Split, type SubEntry } from '../lib/outlineSubs';
import { Say, Spin } from './Beats';
import { LabelLinks, Meta, More, PlaceLink, Proposed, Section } from './Chips';
import { useO } from './ctx';
import { ItemList, ItemRow } from './ItemRow';
import { MustShow } from './Points';
import drafting from './drafting.module.css';
import styles from './outline.module.css';

/** The facts under a part's title: limit, what it is for, what it is, tables, the files it is returned as, what scores it, its conflicts. */
function Facts({ part }: { part: LivePart }) {
  const { o } = useO();
  const cs = o.conflicts.filter((c) => c.parts.includes(part.key));
  return (
    <>
      <Meta label="Limit">{part.limit}</Meta>
      <Meta label="What it is for">{part.purpose && <More text={part.purpose} n={140} />}</Meta>
      <Meta label="What it is">{part.plan && addsToTitle(part.plan.what_it_is, part.title) && <More text={part.plan.what_it_is} n={140} />}</Meta>
      <Meta label="Tables">{part.tables.join('; ')}</Meta>
      {part.returned_as.map((r) => <Meta key={r.name} label={`Returned as ${r.name}`}><More text={`${r.purpose} ${r.why}`.trim()} n={110} /></Meta>)}
      <Meta label="Scored under">{part.criteria.length > 0 && <LabelLinks labels={part.criteria.map((c) => c.label)} />}</Meta>
      <Meta label={cs.length > 1 ? 'Open conflicts' : 'Open conflict'} warn>{cs.length > 0 && cs.map((c, k) => <span key={c.id}>{k > 0 && ' · '}<More text={conflictText(c)} n={90} /></span>)}</Meta>
    </>
  );
}

function Header({ part }: { part: LivePart }) {
  const { o, numbers } = useO();
  const group = o.groups.find((g) => g.key === part.group);
  return (
    <header className={styles.partHead}>
      <p className={styles.partTop}>{part.proposed && <Proposed />}{partTop(part, numbers[part.key] ?? 0)}{group ? ` · ${group.title}` : ''}</p>
      <h2 className={styles.partTitle}>{cleanTitle(part.title)}</h2>
      {part.note && <p className={styles.fixNote}><span aria-hidden>✦ </span>{part.note}</p>}
      <Facts part={part} />
      {part.buyer_words && <blockquote className={styles.quote}><span>The buyer&apos;s words</span><More text={part.buyer_words} n={150} /></blockquote>}
    </header>
  );
}

/** One group of the items: a heading with its count and its items. An item the part only mentions is marked "answered at" where it is. */
function Group({ id, no, title, proposed, entries }: { id: string; no?: string; title: string; proposed?: boolean; entries: SubEntry[] }) {
  const { subFlash } = useO();
  return (
    <section id={id} className={styles.subBlock} aria-labelledby={`${id}-h`} data-flash={subFlash?.id === id}>
      <h3 id={`${id}-h`} className={styles.subHead}>{no && <span className={styles.subNo}>{no}</span>}{title}{proposed && <Proposed />}<span className={styles.count}>{entries.length}</span></h3>
      <ul className={styles.items}>
        {entries.map((e) => (
          <li key={e.item.label}><ItemRow item={e.item} extra={e.also ? <span className={styles.note}>answered at <PlaceLink k={e.item.main} label={e.item.label} /></span> : undefined} /></li>
        ))}
      </ul>
    </section>
  );
}

/** A split part's items in groups: for the whole part, one block per sub-section (while filtering, only those with a match), and a last
 *  block for any item in neither, so nothing is lost. */
function Groups({ partKey, sp, hit, filtering }: { partKey: string; sp: Split; hit: (i: OutlineItem) => boolean; filtering: boolean }) {
  const keep = (es: SubEntry[]) => es.filter((e) => hit(e.item));
  const whole = keep(sp.whole);
  const rest = sp.rest.filter(hit);
  return (
    <>
      {whole.length > 0 && <Group id={wholeId(partKey)} title="For the whole part" entries={whole} />}
      {sp.subs.map((x) => ({ x, es: keep(x.entries) })).filter(({ es }) => !filtering || es.length > 0).map(({ x, es }) => <Group key={x.id} id={x.id} no={x.no} title={x.title} proposed={x.proposed} entries={es} />)}
      {rest.length > 0 && <Group id={restId(partKey)} title="Not in a sub-section" entries={rest.map((item) => ({ item, also: false }))} />}
    </>
  );
}

/** Items answered in the part, one line each, with a filter when there are many; in groups when the part is split. */
function Answered({ part }: { part: LivePart }) {
  const { numbers } = useO();
  const [q, setQ] = useState('');
  const t = q.trim().toLowerCase();
  const hit = (i: OutlineItem) => !t || i.label.toLowerCase().includes(t) || i.text.toLowerCase().includes(t);
  const rows = part.items.filter(hit);
  const sp = splitOf(part, numbers[part.key] ?? 0);
  const filter = part.items.length > 8 && <input className={styles.mini} type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter" aria-label="Filter the items answered here" />;
  return (
    <Section title="Items answered here" count={part.items.length} aside={filter}>
      {part.items.length === 0 && <p className={styles.muted}>No item is answered in full here.</p>}
      {part.items.length > 0 && rows.length === 0 && <p className={styles.muted}>No item matches.</p>}
      {sp ? <Groups partKey={part.key} sp={sp} hit={hit} filtering={t !== ''} /> : <ItemList items={rows} />}
    </Section>
  );
}

/** The items the part only mentions, except those a sub-section already shows. */
function Mentioned({ items }: { items: OutlineItem[] }) {
  if (!items.length) return null;
  return (
    <Section title="Also mentioned here" count={items.length}>
      <ul className={styles.stack}>
        {items.map((a) => (
          <li key={a.label}><ItemRow item={a} extra={<span className={styles.note}>answered at <PlaceLink k={a.main} label={a.label} /></span>} /></li>
        ))}
      </ul>
    </Section>
  );
}

/** What applies to every part of the volume the part is in, one line each. */
function VolumeRules({ group }: { group: string }) {
  const { o } = useO();
  const g = o.groups.find((x) => x.key === group);
  if (!g || !g.rules.length) return null;
  return <Section title={`Applies to all of ${g.title}`} count={g.rules.length}><ItemList items={g.rules} /></Section>;
}

/** Under the part's header: whether the part is split into sub-sections, and why; "Not split" is quiet. */
function SplitLine({ part }: { part: LivePart }) {
  const l = splitLine(part.plan);
  if (!l) return null;
  return (
    <p className={styles.splitLine} data-none={!l.split || undefined}>
      <b>{l.split ? `Split into ${subsWord(l.n)}.` : 'Not split.'}</b> {l.reason && <More text={l.reason} n={150} />}
    </p>
  );
}

function Risk({ text }: { text: string }) {
  const [open, setOpen] = useState(false);
  return <li><button type="button" className={styles.riskBtn} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full risk`} onClick={() => setOpen(!open)}><span className={open ? undefined : styles.clamp}>{text}</span></button></li>;
}

function Risks({ list }: { list: string[] }) {
  if (!list.length) return null;
  return <section className={styles.risks} aria-label="Risks"><h3>Risks</h3><ul>{list.map((r) => <Risk key={r} text={r} />)}</ul></section>;
}

function Faults({ list }: { list: string[] }) {
  const [open, setOpen] = useState(false);
  if (!list.length) return null;
  return (
    <section className={styles.faultBlock} aria-label="Checks failed">
      <button type="button" className={styles.linkBtn} aria-expanded={open} onClick={() => setOpen(!open)}>{list.length} {list.length === 1 ? 'check' : 'checks'} failed {open ? '▾' : '▸'}</button>
      {open && <ul className={styles.faults}>{list.map((f) => <li key={f}>{f}</li>)}</ul>}
    </section>
  );
}

function Guidance({ part }: { part: LivePart }) {
  if (!part.guidance.length) return null;
  return <Section title="Your instructions for it" count={part.guidance.length}><ul className={styles.stack}>{part.guidance.map((g) => <li key={g.id}>{g.id}: {g.words}</li>)}</ul></Section>;
}

function Pager({ part }: { part: LivePart }) {
  const { o, go } = useO();
  const i = o.parts.findIndex((p) => p.key === part.key);
  const to = (p: LivePart | undefined, next: boolean) => {
    if (!p) return <span />;
    const v: View = { t: 'part', key: p.key };
    return <button type="button" data-next={next || undefined} onClick={() => go(v)} aria-label={`${next ? 'Next' : 'Previous'} part: ${cleanTitle(p.title)}`}><small>{next ? 'Next →' : '← Previous'}</small><span>{cleanTitle(p.title)}</span></button>;
  };
  return <footer className={styles.pager}>{to(o.parts[i - 1], false)}{to(o.parts[i + 1], true)}</footer>;
}

const STATE_LINE: Record<'waiting' | 'placing' | 'writing', string> = {
  waiting: 'Waiting: the outline has not got to this part yet.',
  placing: 'Placing items: this part fills in as they arrive.',
  writing: 'Writing what this part must show.',
};

/** While a run goes: where this part is, and the fix being made in it ("Being fixed: …"), then the fix made ("Fixed: …"). */
function LiveLines({ part }: { part: LivePart }) {
  const { run } = useO();
  if (!run) return null;
  const done = run.findings.filter((f) => f.state === 'fixed' && f.parts.includes(part.key)).at(-1);
  const fixed = done?.did.at(-1);
  return (
    <>
      {part.state !== 'ready' && <p className={drafting.partState} role="status" aria-label="Part state"><Spin />{STATE_LINE[part.state]}</p>}
      {part.fixing !== undefined && <div className={drafting.banner} role="status" aria-label="Being fixed"><Spin /><b>Being fixed:</b><span><Say text={part.fixing} /></span></div>}
      {part.fixing === undefined && fixed !== undefined && <div className={drafting.banner} data-done role="status" aria-label="Fixed"><span className={drafting.tick} aria-hidden="true" /><b>Fixed:</b><span><Say text={fixed} /></span></div>}
    </>
  );
}

export function PartBrief({ part }: { part: LivePart }) {
  const { numbers } = useO();
  // A mention a sub-section shows (marked "answered at") is not listed again.
  const placed = splitOf(part, numbers[part.key] ?? 0)?.placed;
  const mentioned = placed ? part.also.filter((a) => !placed.has(a.label)) : part.also;
  return (
    <article aria-label={`${part.key}: ${cleanTitle(part.title)}`}>
      <LiveLines part={part} />
      <Header part={part} />
      <SplitLine part={part} />
      <MustShow part={part} />
      <Answered part={part} />
      <Mentioned items={mentioned} />
      <VolumeRules group={part.group} />
      <Risks list={part.plan?.risks ?? []} />
      <Faults list={part.plan_faults} />
      <Guidance part={part} />
      <Pager part={part} />
    </article>
  );
}

