// While the chat makes or changes the outline: everything the turn is doing, drawn in the middle of the outline page. The plan and the
// tools as in the docked chat, the outline tool's numbered steps in a short log, and, once the tool sends build events, the outline
// itself taking shape: what the buyer asks for, the parts beside the buyer's own, each part with its items arriving and moving, the
// items outside the parts, and the checks with what was done about them. Then the reply as it arrives.
import { useEffect, useRef } from 'react';
import { Disclosure, DisclosurePanel, DisclosureTitle, ProgressCircle } from '@adobe/react-spectrum';
import { ChatMarkdown } from '../chat/Markdown';
import { Steps, Tools } from '../chat/PlanViews';
import { Busy, progressHead } from '../chat/Working';
import { currentLine, type Pending } from '../lib/chatStream';
import {
  OUTSIDE, compareParts, countsLine, draftParts, findingState, findingsInOrder, outsideItems, partCounts,
  type BuildFinding, type BuildItem, type DraftPart, type OutlineDraft,
} from '../lib/outlineBuild';
import { outlineProgress, type LineGroup } from '../lib/outlineProgress';
import { itemLine } from '../lib/outlinePageView';
import { busyLabel, planOf } from '../lib/planView';
import { InlineError } from '../ui/InlineError';
import { Label, Pieces } from './Labels';
import { PlanBlocks } from './PartSection';
import styles from './OutlineLive.module.css';

/** A tick, drawn by the style sheet so it is not part of the line's text. */
const Tick = () => <span className={styles.tick} aria-hidden="true" />;
const Spinner = () => <ProgressCircle isIndeterminate size="S" aria-label="Working on it" UNSAFE_className={styles.spin} />;

/** What a step (or the lines before any step) found. */
function Found({ g }: { g: LineGroup }) {
  return g.lines.length > 0 ? <ul className={styles.found} aria-label="What it found">{g.lines.map((l, i) => <li key={i}>{l}</li>)}</ul> : null;
}

/** Lines of a run with no step heads: the earlier ones ticked, the last one with a spinner while the tool runs. */
function PlainLines({ g, running }: { g: LineGroup; running: boolean }) {
  if (!g.lines.length) return null;
  return (
    <ul className={styles.steps} aria-label="Progress">
      {g.lines.map((l, i) => {
        const now = running && i === g.lines.length - 1;
        return <li key={i} className={now ? styles.line : `${styles.line} ${styles.doneLine}`}>{now ? <Spinner /> : <Tick />}{l}</li>;
      })}
    </ul>
  );
}

/** The outline tool's work: its numbered steps, or its plain lines when it says no steps. */
function Progress({ texts, running }: { texts: string[]; running: boolean }) {
  const p = outlineProgress(texts, running);
  if (!p.steps.length) return <PlainLines g={p.before} running={running} />;
  return (
    <>
      <Found g={p.before} />
      <ol className={styles.steps} aria-label="Steps">
        {p.steps.map((s, i) => (
          <li key={i} aria-label={`Step ${s.k} of ${s.n}: ${s.name}`} aria-current={s.state === 'current' ? 'step' : undefined}>
            <div className={s.state === 'current' ? styles.stepNow : styles.stepDone}>
              {s.state === 'current' ? <Spinner /> : <Tick />}<span className={styles.num}>{s.k}.</span>{s.name}
            </div>
            <Found g={s} />
          </li>
        ))}
        {p.ahead.map((a) => <li key={`ahead-${a.k}`} className={styles.ahead} aria-label={`Step ${a.k} of ${a.n} (not reached yet)`}><span className={styles.num}>{a.k}.</span>Step {a.k} of {a.n}</li>)}
      </ol>
    </>
  );
}

/** A box kept scrolled to its newest line as lines arrive. */
function useNewestInView<T extends HTMLElement>(count: number) {
  const box = useRef<T>(null);
  useEffect(() => { if (box.current) box.current.scrollTop = box.current.scrollHeight; }, [count]);
  return box;
}

/** An item as a line: its label (a link to its facts when the page knows them) and its words, marked when it just arrived or moved. */
const ItemLine = ({ x, changed }: { x: BuildItem; changed: Set<string> }) => (
  <li className={changed.has(x.label) ? styles.fresh : undefined} data-changed={changed.has(x.label) || undefined}><Pieces of={itemLine(x)} /></li>
);

/** The parts the buyer sets out, as the buyer lists them. */
function BuyerParts({ titles }: { titles: string[] }) {
  const n = titles.length;
  return (
    <div>
      <p className={styles.muted}>{n ? `The buyer sets out ${n} ${n === 1 ? 'part' : 'parts'}` : 'The buyer sets out no parts'}</p>
      {n > 0 && <ol aria-label="The buyer's parts">{titles.map((t, i) => <li key={i}>{t}</li>)}</ol>}
    </div>
  );
}

/** What differs between the response's parts and the buyer's, by exact title: the buyer's titles no part has, and the parts added. */
function Differences({ prescribed, d }: { prescribed: string[]; d: OutlineDraft }) {
  const { missing, added } = compareParts(prescribed, d.parts);
  if (!missing.length && !added) return null;
  return (
    <ul className={styles.notes} aria-label="How they differ">
      {missing.map((t) => <li key={t}>No part has the buyer&apos;s title &ldquo;{t}&rdquo;.</li>)}
      {added > 0 && <li>{added} {added === 1 ? 'part' : 'parts'} added that the buyer does not set out.</li>}
    </ul>
  );
}

/** The response's parts, each marked as the buyer's or added, beside the parts the buyer sets out, with what differs by title. */
function PartsCompared({ d }: { d: OutlineDraft }) {
  return (
    <section className={styles.sect} aria-label="Parts of the response">
      <h3>Parts of the response</h3>
      <div className={styles.compare}>
        {d.parts.length > 0 && (
          <ol aria-label="The response's parts">
            {d.parts.map((p) => <li key={p.key}>{p.title}<span className={styles.muted}> · {p.added ? 'added' : 'from the buyer'}</span></li>)}
          </ol>
        )}
        {d.prescribed && <BuyerParts titles={d.prescribed} />}
      </div>
      {d.prescribed && d.parts.length > 0 && <Differences prescribed={d.prescribed} d={d} />}
    </section>
  );
}

/** One part as it takes shape: its title, whose it is, its purpose, how many items it has, the items answered in it (kept scrolled to
 *  the newest), the ones it mentions, and its plan once written. */
function DraftPartBlock({ x, fresh, changed }: { x: DraftPart; fresh: boolean; changed: Set<string> }) {
  const { part, main, also, plan } = x;
  const box = useNewestInView<HTMLUListElement>(main.length);
  const kind = [part.group, part.added ? 'added' : 'from the buyer', plan ? 'written' : ''].filter(Boolean).join(' · ');
  return (
    <section className={fresh ? `${styles.part} ${styles.fresh}` : styles.part} aria-label={part.title} data-changed={fresh || undefined}>
      <h4>{part.title}</h4>
      <p className={styles.muted}>{kind}</p>
      {part.purpose && <p>{part.purpose}</p>}
      <p className={styles.muted}>{partCounts(main.length, also.length)}</p>
      {main.length > 0 && <ul className={styles.items} aria-label="Answered here" ref={box} tabIndex={0}>{main.map((i) => <ItemLine key={i.label} x={i} changed={changed} />)}</ul>}
      {also.length > 0 && (
        <p className={styles.also}>Also mentioned: {also.map((i, k) => <span key={i.label}>{k ? ', ' : ''}<Label label={i.label} /></span>)}</p>
      )}
      {plan && (
        <>
          {plan.what_it_is && <p>What it is: {plan.what_it_is}</p>}
          <PlanBlocks plan={plan} level={5} />
        </>
      )}
    </section>
  );
}

/** The items outside the parts, a count for each place, each folded to its items. */
function Outside({ d, changed }: { d: OutlineDraft; changed: Set<string> }) {
  const items = outsideItems(d);
  const places = OUTSIDE.filter((o) => items[o.where].length > 0);
  if (!places.length) return null;
  return (
    <section className={styles.sect} aria-label="Outside the parts">
      <h3>Outside the parts</h3>
      {places.map((o) => (
        <Disclosure key={o.where} isQuiet UNSAFE_className={styles.fold}>
          <DisclosureTitle level={4}>{o.title} ({items[o.where].length})</DisclosureTitle>
          <DisclosurePanel><ul>{items[o.where].map((x) => <ItemLine key={x.label} x={x} changed={changed} />)}</ul></DisclosurePanel>
        </Disclosure>
      ))}
    </section>
  );
}

/** What the checks found, open ones first, each with its state and what was done about it. */
function Findings({ fs }: { fs: BuildFinding[] }) {
  if (!fs.length) return null;
  return (
    <section className={styles.sect} aria-label="Checks and fixes">
      <h3>Checks and fixes</h3>
      <ul className={styles.findings}>
        {findingsInOrder(fs).map((f) => (
          <li key={f.id} aria-label={f.text}>
            <span>{f.text}</span> <span className={f.state === 'open' ? styles.open : styles.muted}>{findingState(f.state)}</span>
            {f.did.length > 0 && <ul className={styles.did} aria-label="What was done">{f.did.map((x, i) => <li key={i}>{x}</li>)}</ul>}
          </li>
        ))}
      </ul>
    </section>
  );
}

/** The outline as it is being built. */
function Draft({ d }: { d: OutlineDraft }) {
  const changed = new Set(d.changed.items);
  const freshParts = new Set(d.changed.parts);
  return (
    <>
      {d.counts && (
        <section className={styles.sect} aria-label="What the buyer asks for">
          <h3>What the buyer asks for</h3>
          <p>{countsLine(d.counts)}</p>
        </section>
      )}
      {(d.parts.length > 0 || d.prescribed !== null) && <PartsCompared d={d} />}
      {d.parts.length > 0 && (
        <section className={styles.sect} aria-label="The outline">
          <h3>The outline</h3>
          {draftParts(d).map((x) => <DraftPartBlock key={x.part.key} x={x} fresh={freshParts.has(x.part.key)} changed={changed} />)}
        </section>
      )}
      <Outside d={d} changed={changed} />
      <Findings fs={d.findings} />
    </>
  );
}

/** A view's title: what the latest tool to speak does ("Making the outline"), else `fallback`. */
function titleOf(p: Pending, fallback: string): string {
  const latest = p.progress[p.progress.length - 1];
  return (latest && progressHead(latest.name)) ?? fallback;
}

/** The turn as it runs: the plan and tools, the tool's steps in a box kept scrolled to the newest (a short one once the outline itself is
 *  drawn below it), the outline taking shape, and the reply arriving. The line being worked on now is announced politely (only it, not
 *  the growing lists). */
function Turn({ bid, p, title, cls }: { bid: string; p: Pending; title: string; cls: string }) {
  const box = useNewestInView<HTMLDivElement>(p.progress.length);
  const now = currentLine(p);
  const plan = planOf(p.text, p.planning);
  const words = plan ? plan.body : p.text;
  return (
    <section className={cls} aria-label={title}>
      <h2 className={styles.title}>{title}</h2>
      <Busy label={busyLabel(p.text, p.planning, p.tools)} />
      {plan && <Steps bid={bid} plan={plan} />}
      <Tools tools={p.tools} />
      {p.progress.length > 0 && <div className={p.build ? `${styles.log} ${styles.short}` : styles.log} ref={box}><Progress texts={p.progress.map((l) => l.text)} running={now !== null} /></div>}
      <div className={styles.hidden} role="status" aria-live="polite" aria-label="Now">{now?.text ?? ''}</div>
      {p.build && <Draft d={p.build} />}
      {words.trim() && <div className={styles.reply}><ChatMarkdown bid={bid} text={words} streaming /></div>}
      {p.error && <InlineError title="The assistant could not answer" error={p.error} />}
    </section>
  );
}

/** The live view of a chat turn on the outline page, shown while the turn runs (`pending`), and the error of the turn that failed.
 *  `fallback` names the view until a tool says what it does; `centre` puts it in the middle of an empty page. */
export function OutlineLive({ bid, pending, error, fallback, centre }: { bid: string; pending: Pending | null; error: string; fallback: string; centre?: boolean }) {
  const cls = centre ? `${styles.live} ${styles.centre}` : styles.live;
  if (pending) return <Turn bid={bid} p={pending} title={titleOf(pending, fallback)} cls={cls} />;
  return error ? <div className={cls} role="alert"><InlineError title="The assistant could not answer" error={error} /></div> : null;
}
