// What needs the user: the open questions, the open conflicts, the items left out, and the items not placed.
import { useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { OutlineQuestions } from '../chat/OutlineQuestions';
import type { OutlineAnswering } from '../chat/outlineAnswering';
import type { OutlineItem } from '../api/types';
import { conflictLine, conflictLink } from '../lib/outlineView';
import { needsOf, placeTitle, short } from '../lib/outlinePageView';
import { BeatChip, Say } from './Beats';
import { ConflictMark, LabelLink, LabelLinks } from './Chips';
import { useO } from './ctx';
import styles from './outline.module.css';

function Group({ title, count, children }: { title: string; count: number; children: ReactNode }) {
  if (!count) return null;
  return <section className={styles.qGroup} aria-label={title}><h3>{title}<span className={styles.count}>{count}</span></h3><ul>{children}</ul></section>;
}

/** One thing to handle: a one-line headline with its actions below; the full text and the detail open on a click. */
function NeedRow({ lead, text, name, detail, actions }: { lead?: ReactNode; text: string; name: string; detail?: ReactNode; actions?: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <li className={styles.qRow}>
      <div className={styles.needLine}>
        {lead}
        <button type="button" className={styles.needText} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full text of ${name}`} onClick={() => setOpen(!open)}>
          <span className={open ? undefined : styles.clamp}>{text}</span>
        </button>
      </div>
      {open && detail && <div className={styles.needDetail}>{detail}</div>}
      {actions}
    </li>
  );
}

function Conflicts() {
  const { o, bid, goPlace } = useO();
  return (
    <Group title="Open conflicts" count={o.conflicts.length}>
      {o.conflicts.map((c) => (
        <NeedRow key={c.id} name="the conflict" text={conflictLine(c, o.parts)}
          detail={<div className={styles.qMeta}><span>Touches</span>{c.parts.map((k) => <button key={k} type="button" className={styles.textLink} aria-label={`Go to ${placeTitle(k, o)}`} onClick={() => goPlace(k)}>{k}</button>)}<LabelLinks labels={c.labels} /></div>}
          actions={<div className={styles.qBtns}><Link to={conflictLink(bid, c.id)} className={styles.opt} aria-label={`Open in Conflicts: ${short(c.internal ? 'an open conflict' : c.title, 50)}`}>Open in Conflicts</Link></div>} />
      ))}
    </Group>
  );
}

function LeftOut({ items }: { items: OutlineItem[] }) {
  const { openComposer, blocked } = useO();
  return (
    <Group title="Left out" count={items.length}>
      {items.map((i) => (
        <NeedRow key={i.label} name={i.label} lead={<LabelLink label={i.label} />} text={i.text} detail={i.reason ? <p className={styles.why}><b>Why</b> {i.reason}</p> : null}
          actions={<div className={styles.qBtns}><button type="button" className={styles.opt} disabled={blocked !== ''} aria-label={`Put ${i.label} back, in words`} onClick={() => openComposer(`Put ${i.label} back in the outline: `)}>Put back…</button></div>} />
      ))}
    </Group>
  );
}

function NotPlaced({ items }: { items: OutlineItem[] }) {
  return (
    <Group title="Not placed" count={items.length}>
      {items.map((i) => <NeedRow key={i.label} name={i.label} lead={<><LabelLink label={i.label} /><ConflictMark label={i.label} /></>} text={i.text} detail={i.reason ? <p className={styles.why}><b>Why</b> {i.reason}</p> : null} />)}
    </Group>
  );
}

/** While a run goes: what its check could not settle, which becomes a question to answer here when the outline is made. */
function AskedNow() {
  const { run } = useO();
  const asking = run?.asking ?? [];
  return (
    <Group title="Asked while drafting" count={asking.length}>
      {asking.map((f) => (
        <li key={f.id} className={styles.qRow}>
          <div className={styles.needLine}><BeatChip stage="asking" /><span className={styles.needText}><Say text={f.text} /></span></div>
          <p className={styles.why}>I will ask you properly when the outline is made.</p>
        </li>
      ))}
    </Group>
  );
}

/** The queue: what the assistant could not decide alone. */
export function Needs() {
  const { o, chat, run } = useO();
  const n = needsOf(o);
  const total = n.total + (run?.asking.length ?? 0);
  const live = o.answerable && !chat.sending && !chat.noKey;
  const answering: OutlineAnswering | null = o.answerable ? { live, onNone: chat.openDock, onPick: (label, outline_choice) => chat.say(label, { outline_choice }) } : null;
  return (
    <div aria-label="Needs you">
      <h2 className={styles.viewTitle}>Needs you</h2>
      <p className={styles.viewSub} aria-live="polite">{total === 0 ? 'All clear. Nothing is open, left out or not placed.' : `${total} to look at. The assistant could not decide these alone.`}</p>
      <AskedNow />
      <OutlineQuestions outlineId={o.id} questions={o.questions} answers={o.answers} answering={answering} level={2} />
      <Conflicts />
      <LeftOut items={o.left_out} />
      <NotPlaced items={o.not_placed} />
    </div>
  );
}
