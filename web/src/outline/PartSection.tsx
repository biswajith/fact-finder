import type { ReactNode } from 'react';
import type { OutlineItem, OutlinePagePart, OutlinePlan } from '../api/types';
import { alsoLine, itemLine, mustShowLine, partKind, subsectionLine } from '../lib/outlinePageView';
import { Pieces } from './Labels';
import styles from './OutlinePage.module.css';

/** A titled list, left out when it has nothing in it. */
export function Block({ title, count, level = 4, children }: { title: string; count: number; level?: 2 | 4 | 5; children: ReactNode }) {
  if (!count) return null;
  const H = (`h${level}` as const);
  return (
    <section className={styles.block} aria-label={title}>
      <H>{title}</H>
      <ul>{children}</ul>
    </section>
  );
}

/** An item with why it is where it is (when the outline says). */
export const ItemRow = ({ x }: { x: OutlineItem }) => (
  <li><Pieces of={itemLine(x)} />{x.reason && <span className={styles.muted}> ({x.reason})</span>}</li>
);

/** One part of the response: what it is, the items answered in it and mentioned in it, what scores it, and the plan's guidance. */
export function PartSection({ p, parts }: { p: OutlinePagePart; parts: OutlinePagePart[] }) {
  const plan = p.plan;
  const facts = [['Limit', p.limit], ['What it is for', p.purpose], ['What it is', plan?.what_it_is ?? '']].filter(([, v]) => v);
  return (
    <section className={styles.part} aria-label={p.title}>
      <h3>{p.title}</h3>
      <p className={styles.muted}>{partKind(p)}</p>
      {facts.length > 0 && (
        <dl className={styles.facts}>
          {facts.map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}
        </dl>
      )}
      <Block title="Your instructions for it" count={p.guidance.length}>
        {p.guidance.map((g) => <li key={g.id}>{g.id}: {g.words}</li>)}
      </Block>
      <Block title="Answered here in full" count={p.items.length}>
        {p.items.map((x) => (
          <li key={x.label}>
            <Pieces of={itemLine(x)} />
            {x.say && <div className={styles.say}>What to say: {x.say}</div>}
            {x.nothing_to_write && <div className={styles.say}>Nothing to write</div>}
          </li>
        ))}
      </Block>
      <Block title="Also mentioned here" count={p.also.length}>
        {p.also.map((x) => <li key={x.label}><Pieces of={alsoLine(x, parts)} /></li>)}
      </Block>
      <Block title="Scored under" count={p.criteria.length}>
        {p.criteria.map((x) => <li key={x.label}><Pieces of={itemLine(x)} /></li>)}
      </Block>
      {plan && <PlanBlocks plan={plan} />}
      <Block title="Checks failed" count={p.plan_faults.length}>
        {p.plan_faults.map((f) => <li key={f} className={styles.muted}>{f}</li>)}
      </Block>
    </section>
  );
}

/** What a part's plan says it must show (each point with its items), the subsections it is split into, and its risks. */
export function PlanBlocks({ plan, level }: { plan: OutlinePlan; level?: 4 | 5 }) {
  const subsections = plan.split.decision === 'split' ? plan.split.subsections : [];
  return (
    <>
      <Block title="Must show" count={plan.must_show.length} level={level}>
        {plan.must_show.map((m) => <li key={m.text}><Pieces of={mustShowLine(m)} /></li>)}
      </Block>
      <Block title="Split into" count={subsections.length} level={level}>
        {subsections.map((x) => <li key={x.title}><Pieces of={subsectionLine(x)} /></li>)}
      </Block>
      <Block title="Risks" count={plan.risks.length} level={level}>
        {plan.risks.map((r) => <li key={r}>{r}</li>)}
      </Block>
    </>
  );
}
