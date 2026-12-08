import { useEffect, useState, type ReactNode } from 'react';
import { Link } from '../router';
import { useAssistant } from './AssistantContext';
import { Cite, Spark } from './ai';
import type { Block, Cell, Msg, Part, Work } from './scripts';
import styles from './Messages.module.css';

const reduced = () => typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

function Parts({ parts }: { parts: Part[] }): ReactNode {
  return parts.map((p, i) => {
    if (typeof p === 'string') return <span key={i}>{p}</span>;
    if ('fact' in p) return <Cite key={i} fact={p.fact} label={p.label} />;
    return <Link key={i} to={p.to} className={styles.link}>{p.label}</Link>;
  });
}

/** Words in a text block, counting a link or cite as one: the unit the streaming reveals. */
const wordCount = (parts: Part[]) => parts.reduce((n, p) => n + (typeof p === 'string' ? p.split(/\s+/).filter(Boolean).length : 1), 0);
function takeWords(parts: Part[], n: number): Part[] {
  const out: Part[] = [];
  let left = n;
  for (const p of parts) {
    if (left <= 0) break;
    if (typeof p !== 'string') { out.push(p); left -= 1; continue; }
    const toks = p.split(/(\s+)/);
    let s = '';
    for (const t of toks) {
      if (!t) continue;
      if (/^\s+$/.test(t)) { s += t; continue; }
      if (left <= 0) break;
      s += t; left -= 1;
    }
    out.push(s);
  }
  return out;
}

function CellView({ c }: { c: Cell }) {
  return (
    <td>
      <div>{c.text}</div>
      {c.fact ? <Cite fact={c.fact} bid={c.bid} prefix={c.bid} /> : <Cite bid={c.bid} label="fact" prefix={c.bid} />}
    </td>
  );
}

function BlockView({ b, words }: { b: Block; words?: number }) {
  const { openBid } = useAssistant();
  if (b.kind === 'text') return <p className={styles.text}><Parts parts={words === undefined ? b.parts : takeWords(b.parts, words)} />{words !== undefined && words < wordCount(b.parts) && <span className={styles.cursor} aria-hidden />}</p>;
  if (b.kind === 'list') return <ul className={styles.list}>{b.items.map((it, i) => <li key={i} style={{ animationDelay: `${i * 70}ms` }}><Parts parts={it} /></li>)}</ul>;
  if (b.kind === 'openDurham') return <div><button type="button" className={styles.primary} onClick={() => openBid('durham')} aria-label="Open Durham with only Durham in the chat">{b.label}</button></div>;
  return (
    <table className={styles.table}>
      <thead><tr>{b.head.map((h, i) => <th key={i} scope="col">{h}</th>)}</tr></thead>
      <tbody>{b.rows.map((r) => <tr key={r.label}><th scope="row">{r.label}</th>{r.cells.map((c, i) => <CellView key={i} c={c} />)}</tr>)}</tbody>
    </table>
  );
}

function PlanCard({ m }: { m: Extract<Msg, { kind: 'plan' }> }) {
  const { approve, decline, undo } = useAssistant();
  return (
    <div className={styles.plan} role="group" aria-label="Plan">
      <div className={styles.planTitle}><Spark size={12} />Plan</div>
      <ol className={styles.planSteps}>{m.steps.map((s, i) => <li key={i}><Parts parts={s} /></li>)}</ol>
      {m.assumed && <p className={styles.assumed}>I am assuming: {m.assumed}</p>}
      {m.status === 'waiting' && (
        <div className={styles.row}>
          <button type="button" className={styles.primary} onClick={() => approve(m.id)}>Yes, proceed</button>
          <button type="button" className={styles.ghost} onClick={() => decline(m.id)}>No, change the plan</button>
        </div>
      )}
      {m.status === 'no' && <p className={styles.small}>Tell me what to change in the plan.</p>}
      {(m.status === 'yes' || m.status === 'undone') && (
        <p className={styles.changed}>
          {m.status === 'yes'
            ? <><span className={styles.tick}>✓</span>Changed: {m.action.done} · <button type="button" className={styles.undo} onClick={() => undo(m.id)} aria-label={`Undo: ${m.action.done}`}>Undo</button></>
            : <>Undone: {m.action.done}</>}
          {m.action.kind === 'fact' && <span className={styles.small}> It is on Durham&apos;s <Link to="/bids/durham/changes" className={styles.link}>Changes page</Link>.</span>}
        </p>
      )}
    </div>
  );
}

const Chev = () => <svg className={styles.chev} width="10" height="10" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M6 3l5 5-5 5" /></svg>;

/** "Looked in Durham · 14 facts · 2 checks ✓": opens into the steps; while the assistant works the steps appear one by one. */
function WorkLine({ w, shown, running }: { w: Work; shown: number; running: boolean }) {
  const [pin, setPin] = useState<boolean | null>(null);
  const open = pin ?? running;
  return (
    <div className={styles.work}>
      <button type="button" className={`${styles.workBtn} ${running ? styles.running : ''}`} aria-expanded={open} onClick={() => setPin(!open)}>
        {running ? <span className={styles.spin} aria-hidden /> : <Spark size={13} />}
        <span role={running ? 'status' : undefined}>{running ? 'Working…' : w.summary}</span>
        <Chev />
      </button>
      {open && (
        <ol className={styles.steps} aria-label="Steps">
          {w.steps.slice(0, shown).map((s, i) => (
            <li key={i}>{running && i === shown - 1 ? <span className={styles.spin} aria-hidden /> : <span className={styles.tick}>✓</span>}{s}</li>
          ))}
        </ol>
      )}
    </div>
  );
}

/** One assistant turn: the work line, then the answer streamed word by word (instant once seen or with reduced motion). */
function Turn({ m }: { m: Extract<Msg, { kind: 'bot' | 'plan' }> }) {
  const { done, finish } = useAssistant();
  const seen = !!done[m.id] || reduced();
  const blocks: Block[] = m.kind === 'bot' ? m.blocks : [];
  const [shown, setShown] = useState(seen ? m.work.steps.length : 0);
  const [answering, setAnswering] = useState(seen);
  const [at, setAt] = useState(seen ? blocks.length + 1 : 0);
  const [words, setWords] = useState(0);

  useEffect(() => {
    if (seen) { finish(m.id); return; }
    if (shown < m.work.steps.length) {
      const t = window.setTimeout(() => setShown((s) => s + 1), 420);
      return () => window.clearTimeout(t);
    }
    if (!answering) {
      const t = window.setTimeout(() => setAnswering(true), 380);
      return () => window.clearTimeout(t);
    }
  }, [seen, shown, answering, m.id, m.work.steps.length, finish]);

  useEffect(() => {
    if (seen || !answering) return;
    if (at >= blocks.length) { finish(m.id); return; }
    const b = blocks[at];
    if (b.kind === 'text') {
      const total = wordCount(b.parts);
      if (words >= total) { const t = window.setTimeout(() => { setAt(at + 1); setWords(0); }, 60); return () => window.clearTimeout(t); }
      const t = window.setTimeout(() => setWords((w) => w + 1), 25);
      return () => window.clearTimeout(t);
    }
    const t = window.setTimeout(() => { setAt(at + 1); setWords(0); }, b.kind === 'list' ? 140 + b.items.length * 70 : 200);
    return () => window.clearTimeout(t);
  }, [seen, answering, at, words, blocks, m.id, finish]);

  const complete = seen || at >= blocks.length;
  return (
    <div className={styles.bot}>
      <WorkLine w={m.work} shown={shown} running={!answering && !seen} />
      {m.kind === 'plan'
        ? answering && <PlanCard m={m} />
        : blocks.map((b, i) => (i < at || complete
          ? <div key={i}><BlockView b={b} /></div>
          : i === at && answering ? <div key={i} className={styles.block}><BlockView b={b} words={b.kind === 'text' ? words : undefined} /></div> : null))}
    </div>
  );
}

export function Message({ m }: { m: Msg }) {
  if (m.kind === 'divider') return <div className={styles.divider} role="separator" aria-label={m.text}><span>{m.text}</span></div>;
  if (m.kind === 'user') return <div className={styles.user}>{m.text}</div>;
  return <Turn m={m} />;
}

export function Transcript({ size }: { size: 'lg' | 'md' }) {
  const { msgs } = useAssistant();
  return <div className={styles.log} data-size={size} role="log" aria-live="polite">{msgs.map((m) => <Message key={m.id} m={m} />)}</div>;
}
