import { useState, type ReactNode } from 'react';
import { Link } from '../router';
import { LabelChip, Chips, ConflictMark } from './Chips';
import { useO } from './ctx';
import { page, placeTitle, short } from './data';
import s from './outline.module.css';

function Group({ title, count, children, empty }: { title: string; count: number; children: ReactNode[]; empty: string }) {
  return (
    <section className={s.qGroup} aria-label={title}>
      <h3>{title}<span>{count}</span></h3>
      {children.length === 0 ? <p className={s.muted}>{empty}</p> : <ul>{children}</ul>}
    </section>
  );
}

/** One thing to handle: a one-line headline, its actions below; the full text and detail open on a click. */
function NeedRow({ lead, text, detail, actions, name, fresh }: { lead?: ReactNode; text: string; detail: ReactNode; actions: ReactNode; name: string; fresh?: boolean }) {
  const [open, setOpen] = useState(false);
  return (
    <li className={s.qRow} data-fresh={fresh || undefined}>
      <div className={s.needLine}>
        {lead}
        <button type="button" className={s.needText} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full text of ${name}`} onClick={() => setOpen(!open)}><span className={open ? undefined : s.clamp}>{text}</span></button>
      </div>
      {open && <div className={s.needDetail}>{detail}</div>}
      {actions}
    </li>
  );
}

/** The queue: what the assistant could not decide alone. Questions, conflicts, and the items it left out. */
export function Needs() {
  const { answers, answer, snoozed, snooze, decided, decide, goPlace, needsTotal, questions: qs, has, liveOn } = useO();
  const leftOut = page.left_out.filter((i) => has(i.label));
  return (
    <div aria-label="Needs you">
      <h2 className={s.viewTitle}>Needs you</h2>
      <p className={s.viewSub} aria-live="polite">{needsTotal === 0 ? 'All clear. Every question is answered and every left-out item has your decision.' : `${needsTotal} to handle. The assistant could not decide these alone.`}</p>
      <Group title="Questions" count={qs.length} empty="No open questions.">
        {qs.map((q) => answers[q.id] ? (
          <li key={q.id} className={s.qDoneRow}><span className={s.tick} aria-hidden>✓</span><span>Answered: <b>{answers[q.id]}</b></span><button type="button" className={s.linkBtn} onClick={() => answer(q, null)} aria-label={`Undo the answer to question ${q.id}`}>Undo</button></li>
        ) : (
          <NeedRow key={q.id} fresh={liveOn && !!q.finding} name={`question ${q.id}`} text={q.question} detail={<p><Chips labels={q.labels} /></p>}
            actions={<div className={s.qBtns} role="group" aria-label="Answers">{q.options.map((o) => <button key={o} type="button" className={s.opt} onClick={() => answer(q, o)}>{o}</button>)}</div>} />
        ))}
      </Group>
      <Group title="Conflicts" count={page.conflicts.length} empty="No open conflicts.">
        {page.conflicts.map((c) => snoozed.includes(c.id) ? (
          <li key={c.id} className={s.qDoneRow}><span className={s.tick} aria-hidden>·</span><span className={s.muted}>Not now: {short(c.title, 70)}</span><button type="button" className={s.linkBtn} onClick={() => snooze(c.id, false)}>Undo</button></li>
        ) : (
          <NeedRow key={c.id} name="the conflict" text={c.title}
            detail={<div className={s.qMeta}><span>Touches</span>{c.parts.map((k) => <button key={k} type="button" className={s.textLink} aria-label={`Go to ${placeTitle(k)}`} onClick={() => goPlace(k)}>{k === 'whole' ? 'Whole response' : k}</button>)}<Chips labels={c.labels} /></div>}
            actions={<div className={s.qBtns}>
              <Link to={`/bids/durham/conflicts?id=${encodeURIComponent(c.id)}`} className={s.opt} aria-label={`Open in Conflicts: ${short(c.title, 50)}`}>Open in Conflicts</Link>
              <button type="button" className={s.linkBtn} onClick={() => snooze(c.id, true)}>Not now</button>
            </div>} />
        ))}
      </Group>
      <Group title="Left out" count={leftOut.length} empty="Nothing was left out.">
        {leftOut.map((i) => decided[i.label] ? (
          <li key={i.label} className={s.qDoneRow}><span className={s.tick} aria-hidden>✓</span><span>{i.label}: {decided[i.label] === 'kept' ? 'kept out' : 'put back (the assistant will place it)'}</span><button type="button" className={s.linkBtn} onClick={() => decide(i.label, null)} aria-label={`Undo the decision on ${i.label}`}>Undo</button></li>
        ) : (
          <NeedRow key={i.label} name={i.label} lead={<LabelChip label={i.label} />} text={i.text}
            detail={i.reason ? <p className={s.why}><b>Why</b> {i.reason}</p> : null}
            actions={<div className={s.qBtns}><button type="button" className={s.opt} onClick={() => decide(i.label, 'kept')} aria-label={`Keep ${i.label} out`}>Keep out</button><button type="button" className={s.opt} onClick={() => decide(i.label, 'back')} aria-label={`Put ${i.label} back`}>Put back</button></div>} />
        ))}
      </Group>
      {page.not_placed.length > 0 && (
        <Group title="Not placed" count={page.not_placed.length} empty="">
          {page.not_placed.map((i) => <NeedRow key={i.label} name={i.label} lead={<><LabelChip label={i.label} /><ConflictMark label={i.label} /></>} text={i.text} detail={null} actions={null} />)}
        </Group>
      )}
    </div>
  );
}
