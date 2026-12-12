// One section of the proposal outline: its number, title, kind and planning fields, the buyer's words, what scores it, the requirements answered
// here under the buyer's headings, the ones only mentioned, and the facts code checked. A form no criterion scores is a checklist instead.
// Nothing here says what to write; that is the content outline's (docs/outline-ui-spec.md).
import { Link } from 'react-router';
import { cleanTitle, partTop, type View } from '../lib/outlinePageView';
import type { LivePart } from '../lib/outlineLive';
import { checkedOf, headingGroups, isChecklist } from '../lib/outlineSection';
import { conflictLink } from '../lib/outlineView';
import { InlineError } from '../ui/InlineError';
import { Say, Spin } from './Beats';
import { More, PlaceLink, Proposed, Section } from './Chips';
import { useO } from './ctx';
import { ItemList, ItemRow } from './ItemRow';
import { DueField, OwnerField, PagesField, ReviewerField, StatusField } from './PlanFields';
import { usePlanSave } from './usePlanSave';
import drafting from './drafting.module.css';
import plan from './plan.module.css';
import styles from './outline.module.css';

function Field({ name, children }: { name: string; children: React.ReactNode }) {
  return <label className={plan.field}><span>{name}</span>{children}</label>;
}

/** The section's planning fields, edited here as in its row of the Plan table. */
function Fields({ part, no }: { part: LivePart; no: number }) {
  const { bid } = useO();
  const { save, error } = usePlanSave(bid);
  return (
    <>
      <div className={plan.fields}>
        <Field name="Owner"><OwnerField keys={[part.key]} value={part.owner} label={`Owner of section ${no}`} save={save} /></Field>
        <Field name="Reviewer"><ReviewerField part={part} no={no} save={save} /></Field>
        <Field name="Pages"><PagesField part={part} no={no} save={save} /></Field>
        <Field name="Draft due"><DueField part={part} no={no} save={save} /></Field>
        <Field name="Status"><StatusField part={part} no={no} save={save} /></Field>
      </div>
      {error !== null && error !== undefined && <InlineError title="The change was not made" error={error} />}
    </>
  );
}

function Header({ part }: { part: LivePart }) {
  const { o, numbers } = useO();
  const no = numbers[part.key] ?? 0;
  const group = o.groups.find((g) => g.key === part.group);
  return (
    <header className={styles.partHead}>
      <p className={styles.partTop}>{part.proposed && <Proposed />}{partTop(part, no)}{part.proposed ? ' · added: the buyer\'s format does not name it' : ''}{group ? ` · ${group.title}` : ''}{isChecklist(part) ? ' · checklist' : ''}</p>
      <h2 className={styles.partTitle}>{cleanTitle(part.title)}</h2>
      {part.note && <p className={styles.fixNote}><span aria-hidden>✦ </span>{part.note}</p>}
      <Fields part={part} no={no} />
      <p className={styles.meta}><b>Page limit</b> {part.limit || 'none given by the buyer'}</p>
      {part.returned_as.length > 0 && <p className={styles.meta}><b>Returned as</b> {part.returned_as.map((r) => r.name).join(', ')}</p>}
      {part.buyer_words && <blockquote className={styles.quote}><span>The buyer&apos;s words</span><More text={part.buyer_words} n={150} /></blockquote>}
    </header>
  );
}

/** The criteria placed at the section, or where to find the ones that score the whole response. */
function ScoredBy({ part }: { part: LivePart }) {
  const { o, go } = useO();
  return (
    <Section title="Scored by" count={part.criteria.length}>
      {part.criteria.length > 0 ? <ItemList items={part.criteria} label="Criteria that score this section" /> : (
        <p className={styles.muted}>
          No criterion scores this section on its own.
          {o.whole_criteria.length > 0 && <> {o.whole_criteria.length} {o.whole_criteria.length === 1 ? 'criterion scores' : 'criteria score'} the whole response (<button type="button" className={styles.linkBtn} onClick={() => go({ t: 'whole' })}>see Whole response</button>).</>}
        </p>
      )}
    </Section>
  );
}

/** The requirements answered here, grouped under the buyer's heading each came from, pass/fail first. */
function Requirements({ part }: { part: LivePart }) {
  const groups = headingGroups(part.items);
  return (
    <Section title="Requirements answered here" count={part.items.length}>
      {part.items.length === 0 && <p className={styles.muted}>None answered in full here.</p>}
      {groups.length > 1 && <p className={styles.muted}>Grouped by where the buyer asks for each one. These are the buyer&apos;s headings, not headings for the response.</p>}
      {groups.map((g) => (
        <div key={g.heading}>
          {groups.length > 1 && <h4 className={plan.heading}>Buyer&apos;s {g.heading} <span>{g.reqs.length}</span></h4>}
          <ItemList items={g.reqs.map((r) => r.item)} label={groups.length > 1 ? `Requirements under ${g.heading}` : 'Requirements answered here'} />
        </div>
      ))}
    </Section>
  );
}

/** A form or attachment no criterion scores: what must be filled in or attached. The boxes do not record progress. */
function Checklist({ part }: { part: LivePart }) {
  return (
    <Section title="Fill in or attach" count={part.items.length}>
      {part.items.length === 0 && <p className={styles.muted}>Nothing is asked of it directly.</p>}
      <ul className={styles.items} aria-label="Fill in or attach">
        {part.items.map((i) => <li key={i.label} className={plan.check}><span className={plan.box} aria-hidden /><div className={plan.checkBody}><ItemRow item={i} /></div></li>)}
      </ul>
    </Section>
  );
}

/** The items the section only mentions, each with the section where it is answered in full. */
function Mentioned({ part }: { part: LivePart }) {
  if (!part.also.length) return null;
  return (
    <Section title="Also mentioned here" count={part.also.length}>
      <p className={styles.muted}>Answered in full in another section; mention it here in one line.</p>
      <ul className={styles.stack}>
        {part.also.map((a) => <li key={a.label}><ItemRow item={a} extra={<span className={styles.note}>answered in <PlaceLink k={a.main} label={a.label} /></span>} /></li>)}
      </ul>
    </Section>
  );
}

/** What applies to every section of the volume this one is in, one line each. */
function VolumeRules({ group }: { group: string }) {
  const { o } = useO();
  const g = o.groups.find((x) => x.key === group);
  if (!g || !g.rules.length) return null;
  return <Section title={`Applies to all of ${g.title}`} count={g.rules.length}><ItemList items={g.rules} /></Section>;
}

/** The facts code checked about the section; an open conflict links to the Conflicts page. */
function Checked({ part }: { part: LivePart }) {
  const { o, bid } = useO();
  const facts = checkedOf(part, o.conflicts);
  if (!facts.length) return null;
  return (
    <Section title="Checked" count={facts.length}>
      <ul className={plan.facts}>
        {facts.map((f) => <li key={f.text}>{f.text}{f.conflictId && <> <Link to={conflictLink(bid, f.conflictId)}>Open in Conflicts</Link></>}</li>)}
      </ul>
      <p className={styles.muted}>Facts the app checks itself, with no model.</p>
    </Section>
  );
}

function Pager({ part }: { part: LivePart }) {
  const { o, go } = useO();
  const i = o.parts.findIndex((p) => p.key === part.key);
  const to = (p: LivePart | undefined, next: boolean) => {
    if (!p) return <span />;
    const v: View = { t: 'part', key: p.key };
    return <button type="button" data-next={next || undefined} onClick={() => go(v)} aria-label={`${next ? 'Next' : 'Previous'} section: ${cleanTitle(p.title)}`}><small>{next ? 'Next →' : '← Previous'}</small><span>{cleanTitle(p.title)}</span></button>;
  };
  return <footer className={styles.pager}>{to(o.parts[i - 1], false)}{to(o.parts[i + 1], true)}</footer>;
}

const STATE_LINE: Record<'waiting' | 'placing' | 'writing', string> = {
  waiting: 'Waiting: the outline has not got to this section yet.',
  placing: 'Placing items: this section fills in as they arrive.',
  writing: 'Finishing this section.',
};

/** While a run goes: where this section is, and the fix being made in it ("Being fixed: …"), then the fix made ("Fixed: …"). */
function LiveLines({ part }: { part: LivePart }) {
  const { run } = useO();
  if (!run) return null;
  const done = run.findings.filter((f) => f.state === 'fixed' && f.parts.includes(part.key)).at(-1);
  const fixed = done?.did.at(-1);
  return (
    <>
      {part.state !== 'ready' && <p className={drafting.partState} role="status" aria-label="Section state"><Spin />{STATE_LINE[part.state]}</p>}
      {part.fixing !== undefined && <div className={drafting.banner} role="status" aria-label="Being fixed"><Spin /><b>Being fixed:</b><span><Say text={part.fixing} /></span></div>}
      {part.fixing === undefined && fixed !== undefined && <div className={drafting.banner} data-done role="status" aria-label="Fixed"><span className={drafting.tick} aria-hidden="true" /><b>Fixed:</b><span><Say text={fixed} /></span></div>}
    </>
  );
}

export function SectionView({ part }: { part: LivePart }) {
  const checklist = isChecklist(part);
  return (
    <article aria-label={`${part.key}: ${cleanTitle(part.title)}`}>
      <LiveLines part={part} />
      <Header part={part} />
      {checklist ? <Checklist part={part} /> : <><ScoredBy part={part} /><Requirements part={part} /></>}
      <Mentioned part={part} />
      <VolumeRules group={part.group} />
      <Checked part={part} />
      <Pager part={part} />
    </article>
  );
}
