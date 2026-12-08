// A part as a writer's brief: what it is, what it must show, the items answered here, the ones only mentioned, how it is split, its risks.
import { useState } from 'react';
import type { OutlineItem, OutlinePlan } from '../api/types';
import { addsToTitle, cleanTitle, conflictText, partTop, type View } from '../lib/outlinePageView';
import type { LivePart } from '../lib/outlineLive';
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

/** Items answered in the part, one line each, with a filter when there are many. */
function Answered({ part }: { part: LivePart }) {
  const [q, setQ] = useState('');
  const t = q.trim().toLowerCase();
  const rows = part.items.filter((i) => !t || i.label.toLowerCase().includes(t) || i.text.toLowerCase().includes(t));
  const filter = part.items.length > 8 && <input className={styles.mini} type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter" aria-label="Filter the items answered here" />;
  return (
    <Section title="Items answered here" count={part.items.length} aside={filter}>
      {part.items.length === 0 && <p className={styles.muted}>No item is answered in full here.</p>}
      {part.items.length > 0 && rows.length === 0 && <p className={styles.muted}>No item matches.</p>}
      <ItemList items={rows} />
    </Section>
  );
}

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

function Split({ plan }: { plan: OutlinePlan }) {
  const sp = plan.split;
  if (!sp.subsections.length && !sp.at_part_level.length) return sp.reason ? <p className={styles.muted}><b>No split.</b> <More text={sp.reason} n={150} /></p> : null;
  return (
    <Section title="Split into" count={sp.subsections.length}>
      <p className={styles.muted}><b>{sp.decision === 'split' ? 'Split' : 'No split'}.</b> <More text={sp.reason} n={150} /></p>
      <div className={styles.subs}>
        {sp.subsections.map((x) => <div key={x.title}><div className={styles.subTitle}>{x.title}{x.proposed && <> <Proposed /></>}</div><LabelLinks labels={x.labels} /></div>)}
      </div>
      <Meta label="Stays at part level">{sp.at_part_level.length > 0 && <LabelLinks labels={sp.at_part_level} />}</Meta>
    </Section>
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
  return (
    <article aria-label={`${part.key}: ${cleanTitle(part.title)}`}>
      <LiveLines part={part} />
      <Header part={part} />
      <MustShow part={part} />
      <Answered part={part} />
      <Mentioned items={part.also} />
      <VolumeRules group={part.group} />
      {part.plan && <Split plan={part.plan} />}
      <Risks list={part.plan?.risks ?? []} />
      <Faults list={part.plan_faults} />
      <Guidance part={part} />
      <Pager part={part} />
    </article>
  );
}

