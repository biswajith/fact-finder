import { useEffect, useState } from 'react';
import { useAssistant } from '../assistant/AssistantContext';
import { Cite, Pop, Spark } from '../assistant/ai';
import { NOT_FOUND, WIDGETS, ALWAYS, isWidget, sectionOf, titleOf, visibleCards, type CardKey, type Overview, type Role } from '../assistant/overviewData';
import { conflicts, overviews, sections } from '../durham';
import { Link, href } from '../router';
import styles from './PlannedOverviewPage.module.css';

const FACTS = '/bids/durham/facts';
const clip = (s: string, k = 230) => (s.length > k ? `${s.slice(0, k).replace(/[,;:.\s]+\S*$/, '')}…` : s);
const firstPage = (p: string) => p.split(';')[0].trim();
const WIDGET_FACTS: Record<string, number> = { buyerTold: 6, risks: overviews.All.counts.risk, insuranceAll: 9, whatChanged: 4 };
const ROLE_NAME: Record<Role, string> = { manager: 'a bid manager', writer: 'a bid writer' };

const REASON: Record<CardKey, string> = {
  gates: 'Always shown: missing a gate costs the most.',
  submission: 'Always shown: how and when to send the proposal.',
  dates: 'Always shown: 21 dates were read and some move with each addendum.',
  buyer: 'Kept: 104 facts about the buyer, useful context for the writer.',
  scoring: 'Kept: the scoring method and criteria were read.',
  contract: 'Kept: 74 contract facts, including insurance and payment.',
  requirements: 'Kept: 154 requirements, the bulk of the writing work.',
  questions: 'Kept: 28 clarification facts, two unclear points.',
  buyerTold: 'Added: a call transcript was uploaded.',
  risks: 'Added from the library: risk facts were found in this bid.',
  insuranceAll: 'Added because you asked for every insurance level.',
  whatChanged: 'Added: a new addendum was read.',
};
const LEFT_OFF: [string, string][] = [['Clarifications', 'left off when no answered question was found in what was read.']];

function bulletsFor(role: Role): { text: string; fact?: string; page?: string }[] {
  const sec = (k: string, i: number) => sections.find((s) => s.key === k)!.rows[i];
  const open = conflicts.filter((c) => c.status === 'open');
  const a = role === 'manager' ? sec('submission', 0) : sec('requirements', 1);
  const b = role === 'manager' ? sec('gates', 0) : sec('scoring', 0);
  return [
    { text: clip(a.text, 120), fact: a.fact_ids[0], page: firstPage(a.page) },
    { text: clip(b.text, 120), fact: b.fact_ids[0], page: firstPage(b.page) },
    { text: `${open.length} conflicts are still open between the RFP and its addendum.`, fact: open[0].fact_ids[0] },
  ];
}

function Body({ k }: { k: CardKey }) {
  if (isWidget(k)) {
    const w = WIDGETS[k];
    return <dl className={styles.rows}>{w.rows.map((r, i) => <div key={i} className={styles.rowItem}><dt>{r.row}</dt><dd>{r.text}</dd></div>)}</dl>;
  }
  const s = sectionOf(k);
  if (!s) return null;
  const rows = k === 'dates' ? s.rows.filter((r) => r.row).slice(0, 5) : s.rows.slice(0, 3);
  return (
    <dl className={styles.rows}>
      {rows.map((r, i) => (
        <div key={i} className={styles.rowItem}>
          <dt>{r.row}</dt>
          <dd>{clip(r.text, 150)}{r.fact_ids[0] && <> <Cite fact={r.fact_ids[0]} label={r.page ? `p. ${firstPage(r.page)}` : undefined} /></>}</dd>
        </div>
      ))}
    </dl>
  );
}

/** One card of the Overview as an accordion row: the header always shows; the body, the not-found line and the footer only while it is open. */
function CardView({ k, o, pos, count, open, toggle }: { k: CardKey; o: Overview; pos: number; count: number; open: boolean; toggle: () => void }) {
  const { hideCard, moveCard, prefill, flash } = useAssistant();
  const title = titleOf(k);
  const always = ALWAYS.includes(k);
  const added = isWidget(k);
  const nf = NOT_FOUND[k];
  const s = sectionOf(k);
  const n = isWidget(k) ? WIDGET_FACTS[k] : s?.fact_count ?? 0;
  return (
    <section className={`${styles.card} ${flash?.key === k ? styles.flash : ''}`} aria-labelledby={`p-${k}`} data-open={open || undefined} style={{ animationDelay: `${(pos % 8) * 50}ms` }}>
      <header className={styles.cardHead}>
        <h2 className={styles.h}>
          <button type="button" id={`p-${k}`} className={styles.fold} aria-expanded={open} aria-controls={`b-${k}`} onClick={toggle}>
            <span className={styles.chev} data-open={open || undefined} aria-hidden>▸</span>{title}
          </button>
        </h2>
        {added && <span className={styles.badge} title="Made or picked by the assistant for this bid"><Spark size={11} />Added by the assistant</span>}
        {always && <span className={styles.lockHint} title="Gates, Submission and Key dates can't be hidden: missing one costs the most"><svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden><rect x="3" y="7" width="10" height="7" rx="2" /><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" /></svg>Always shown</span>}
        <span style={{ flex: 1 }} />
        <span className={styles.hoverTools}>
          <button type="button" className={styles.askCard} aria-label={`Ask about ${title}`} onClick={() => prefill(`What matters most on the ${title} card for this bid?`)}><Spark size={12} />Ask about this card</button>
          {!o.standard && (
            <Pop label={`${title} options`} align="end" trigger={({ toggle }) => (
              <button type="button" className={styles.kebab} aria-label={`Options for ${title}`} onClick={toggle}>
                <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden><circle cx="3" cy="8" r="1.4" /><circle cx="8" cy="8" r="1.4" /><circle cx="13" cy="8" r="1.4" /></svg>
              </button>
            )}>
              {(close) => (
                <div className={styles.menu} role="menu">
                  <button type="button" role="menuitem" disabled={always} onClick={() => { hideCard(k); close(); }}>{always ? 'Hide (always shown)' : 'Hide'}</button>
                  <button type="button" role="menuitem" disabled={pos === 0} onClick={() => { moveCard(k, -1); close(); }}>Move up</button>
                  <button type="button" role="menuitem" disabled={pos === count - 1} onClick={() => { moveCard(k, 1); close(); }}>Move down</button>
                </div>
              )}
            </Pop>
          )}
        </span>
      </header>
      {!open && <span className={styles.closedMeta}>From {n} facts{nf ? ' · something not found' : ''}</span>}
      {open && (
        <div id={`b-${k}`} className={styles.foldBody}>
          <Body k={k} />
          {nf && <p className={styles.nf}>Not found in what was read: {nf}.</p>}
          <footer className={styles.foot}>
            <span>From {n} facts</span><span className={styles.ok}>✓ Checked</span>
            <span style={{ flex: 1 }} />
            {s && <Link to={href(FACTS, { cats: s.codes.join(',') })}>Show the facts ({s.fact_count})</Link>}
          </footer>
        </div>
      )}
    </section>
  );
}

const PLAN_STEPS = ['Read 3 documents', 'Checked 7 must-knows', 'Picked 9 cards'];

function Skeletons() {
  return (
    <div className={styles.col} aria-hidden>
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className={styles.skelCard}>
          <div className={styles.skel} style={{ width: '40%', height: 16 }} />
          {i === 0 && [90, 75, 82, 60].map((w, j) => <div key={j} className={styles.skel} style={{ width: `${w}%` }} />)}
        </div>
      ))}
    </div>
  );
}

export function PlannedOverviewPage() {
  const { overview: o, setRole, setStandard, showCard, triggerSuggestion, answerSuggestion, planSeen, setPlanSeen, flash } = useAssistant();
  const cards = visibleCards(o);
  const hidden = o.standard ? [] : o.hidden;

  // The cards stack in one column as an accordion; the first is open, any number can be open at once.
  const [open, setOpen] = useState<Set<CardKey>>(() => new Set(cards.slice(0, 1)));
  const toggle = (k: CardKey) => setOpen((x) => { const n = new Set(x); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const allOpen = cards.length > 0 && cards.every((k) => open.has(k));
  // A card the assistant or "show again" points at opens.
  useEffect(() => { const k = flash?.key as CardKey | undefined; if (k && cards.includes(k)) setOpen((x) => (x.has(k) ? x : new Set(x).add(k))); }, [flash, cards]);

  const [step, setStep] = useState(planSeen ? PLAN_STEPS.length : 0);
  const planning = step < PLAN_STEPS.length;
  useEffect(() => {
    if (!planning) { setPlanSeen(true); return; }
    const t = window.setTimeout(() => setStep((s) => s + 1), 500);
    return () => window.clearTimeout(t);
  }, [planning, step, setPlanSeen]);
  const replay = () => { setPlanSeen(false); setStep(0); };

  const bullets = bulletsFor(o.role);

  return (
    <div className={styles.page}>
      <div className={styles.head}>
        <div>
          <h1 className={styles.title}>Durham</h1>
          <div className={styles.sub}>Overview · {o.standard ? 'the standard layout' : 'laid out by the assistant'}</div>
        </div>
      </div>

      {planning ? (
        <div className={styles.planning} role="status" aria-label="The assistant is laying out the Overview">
          <div className={styles.planTop}><Spark size={16} />Laying out Durham for you…<span style={{ flex: 1 }} /><button type="button" className={styles.skip} onClick={() => setStep(PLAN_STEPS.length)}>Skip</button></div>
          <ul className={styles.planSteps}>
            {PLAN_STEPS.slice(0, step + 1).map((s, i) => <li key={s}>{i < step ? <span className={styles.tick}>✓</span> : <span className={styles.spin} aria-hidden />}{s}</li>)}
          </ul>
        </div>
      ) : (
        <section className={styles.brief} aria-label="What matters on Durham today">
          <div className={styles.briefTop}>
            <h2 className={styles.briefTitle}><Spark size={16} />What matters on Durham today</h2>
            <span style={{ flex: 1 }} />
            <div className={styles.tools}>
              <div className={styles.seg} role="radiogroup" aria-label="Read as">
                {(['manager', 'writer'] as Role[]).map((r) => (
                  <button key={r} type="button" role="radio" aria-checked={o.role === r} disabled={o.arranged || o.standard} onClick={() => setRole(r)}>{r === 'manager' ? 'Bid manager' : 'Bid writer'}</button>
                ))}
              </div>
              <Pop label="Why these cards" align="end" trigger={({ toggle, open }) => <button type="button" className={styles.btn} aria-expanded={open} onClick={toggle}>Why these cards</button>}>
                {() => (
                  <div className={styles.why}>
                    <div className={styles.whyTitle}><Spark size={13} />One reason per card</div>
                    {cards.map((k) => <div key={k} className={styles.whyRow}><span><b>{titleOf(k)}</b>: {REASON[k]}</span></div>)}
                    {LEFT_OFF.map(([t, r]) => <div key={t} className={`${styles.whyRow} ${styles.whyOff}`}><span><b>{t}</b> {r}</span></div>)}
                    <div className={`${styles.whyRow} ${styles.whyOff}`}><span>{o.role === 'manager' ? 'Order for a bid manager: gates, submission and dates first.' : 'Order for a bid writer: requirements and buyer background first.'}</span></div>
                  </div>
                )}
              </Pop>
              <button type="button" className={styles.btn} onClick={() => setStandard(!o.standard)}>{o.standard ? 'Back to the assistant’s layout' : 'Show the standard Overview'}</button>
            </div>
          </div>
          <ul className={styles.bullets}>
            {bullets.map((b, i) => (
              <li key={`${o.role}-${i}`} style={{ animationDelay: `${i * 80}ms` }}>
                <Spark size={12} />
                <span>{b.text} <Cite fact={b.fact} label={b.page ? `p. ${b.page}` : undefined} /></span>
              </li>
            ))}
          </ul>
          <div className={styles.lock}>For {ROLE_NAME[o.role]}{o.arranged && !o.standard ? '. The role order is locked: you arranged this Overview.' : '.'}</div>
        </section>
      )}

      {!planning && o.arranged && !o.standard && o.suggestion !== 'shown' && (
        <div className={styles.banner}><Spark size={14} /><span className={styles.grow}>You arranged this Overview. I will only suggest changes from here, never move a card myself.</span></div>
      )}
      {!planning && o.standard && <div className={styles.banner}><span className={styles.grow}>Standard Overview: the eight built-in cards in the usual order.</span></div>}
      {!planning && o.suggestion === 'shown' && (
        <div className={styles.banner} role="group" aria-label="Suggestion from the assistant">
          <Spark size={14} />
          <span className={styles.grow}>New addendum read: add What changed?</span>
          <button type="button" className={styles.yes} onClick={() => answerSuggestion(true)} aria-label="Add the What changed card">Add</button>
          <button type="button" className={styles.no} onClick={() => answerSuggestion(false)} aria-label="No thanks, leave What changed off">No thanks</button>
        </div>
      )}
      {!planning && hidden.length > 0 && (
        <div className={styles.hidden}>Hidden:
          {hidden.map((k) => (
            <button key={k} type="button" className={`${styles.hiddenBtn} ${flash?.key === k ? styles.flash : ''}`} onClick={() => showCard(k)} aria-label={`Show ${titleOf(k)} again`}>{titleOf(k)}: show again</button>
          ))}
        </div>
      )}

      {planning ? <Skeletons /> : (
        <div className={styles.col}>
          <div className={styles.stackHead}>
            <span>{cards.length} sections</span>
            <span style={{ flex: 1 }} />
            <button type="button" className={styles.btn} onClick={() => setOpen(allOpen ? new Set() : new Set(cards))}>{allOpen ? 'Collapse all' : 'Expand all'}</button>
          </div>
          {cards.map((k, i) => <CardView key={k} k={k} o={o} pos={i} count={cards.length} open={open.has(k)} toggle={() => toggle(k)} />)}
        </div>
      )}

      <div className={styles.mock}>
        <span>Mock controls</span>
        <button type="button" className={styles.btn} onClick={replay}>Replay the planning moment</button>
        <button type="button" className={styles.btn} onClick={triggerSuggestion} disabled={!o.arranged || o.suggestion === 'shown' || o.suggestion === 'added'} aria-label="Mock control: pretend an addendum was just read">Mock: an addendum was just read</button>
        {!o.arranged && <span>Move or hide a card first: before that the assistant would lay it out itself.</span>}
      </div>
    </div>
  );
}
