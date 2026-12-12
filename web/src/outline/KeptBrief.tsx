// The pieces of the old writer's brief that say what to write: the section plan's "What it is", how it is split, its risks, the checks its plan
// failed, and the instructions for it. The proposal outline has no plan, so nothing draws them now.
import { useState } from 'react';
import { addsToTitle } from '../lib/outlinePageView';
import type { LivePart } from '../lib/outlineLive';
import { splitLine, subsWord } from '../lib/outlineSubs';
import { More, Section } from './Chips';
import styles from './outline.module.css';

/** Kept for the content-outline tool (docs/outline-ui-spec.md). */
export function WhatItIs({ part }: { part: LivePart }) {
  if (!part.plan || !addsToTitle(part.plan.what_it_is, part.title)) return null;
  return <p className={styles.meta}><b>What it is</b> <More text={part.plan.what_it_is} n={140} /></p>;
}

/** Kept for the content-outline tool (docs/outline-ui-spec.md). */
export function SplitLine({ part }: { part: LivePart }) {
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

/** Kept for the content-outline tool (docs/outline-ui-spec.md). */
export function Risks({ list }: { list: string[] }) {
  if (!list.length) return null;
  return <section className={styles.risks} aria-label="Risks"><h3>Risks</h3><ul>{list.map((r) => <Risk key={r} text={r} />)}</ul></section>;
}

/** Kept for the content-outline tool (docs/outline-ui-spec.md). */
export function Faults({ list }: { list: string[] }) {
  const [open, setOpen] = useState(false);
  if (!list.length) return null;
  return (
    <section className={styles.faultBlock} aria-label="Checks failed">
      <button type="button" className={styles.linkBtn} aria-expanded={open} onClick={() => setOpen(!open)}>{list.length} {list.length === 1 ? 'check' : 'checks'} failed {open ? '▾' : '▸'}</button>
      {open && <ul className={styles.faults}>{list.map((f) => <li key={f}>{f}</li>)}</ul>}
    </section>
  );
}

/** Kept for the content-outline tool (docs/outline-ui-spec.md). */
export function Guidance({ part }: { part: LivePart }) {
  if (!part.guidance.length) return null;
  return <Section title="Your instructions for it" count={part.guidance.length}><ul className={styles.stack}>{part.guidance.map((g) => <li key={g.id}>{g.id}: {g.words}</li>)}</ul></Section>;
}
