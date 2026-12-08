import { useEffect, useRef, useState } from 'react';
import { useAssistant } from '../assistant/AssistantContext';
import { Spark } from '../assistant/ai';
import { allBids, daysTo, dueText as dueOf, needsYou, TODAY, type MockBid } from '../assistant/bids';
import { usePinned } from '../assistant/pins';
import { Composer } from '../assistant/Composer';
import { Transcript } from '../assistant/Messages';
import { MOCK_OPEN, suggestionsFor } from '../assistant/scripts';
import { Link, useRoute } from '../router';
import { useIntake } from '../store';
import styles from './HomePage.module.css';

const dayName = TODAY.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' });

const READING = { done: 3, of: 7 };

function dueText(b: MockBid): { text: string; soon: boolean } {
  if (b.status === 'Submitted') return { text: 'Submitted', soon: false };
  const d = dueOf(b);
  return { text: d.tone === 'late' ? 'Past due' : d.text === 'Due today' ? d.text : d.text.startsWith('in ') ? `Due ${d.text}` : d.text, soon: d.tone === 'soon' };
}

let briefed = false;

function Briefing() {
  const { ask } = useAssistant();
  const { go } = useRoute();
  const [ready, setReady] = useState(briefed);
  useEffect(() => {
    if (ready) return;
    const t = window.setTimeout(() => { briefed = true; setReady(true); }, 900);
    return () => window.clearTimeout(t);
  }, [ready]);
  const nd = daysTo('2026-12-20');
  const items = [
    { id: 'caldera', text: <><b>Caldera</b>: Addendum 2 was read, <span className={styles.muted}>it moved 2 dates</span></>, label: 'Review', aria: 'Review Caldera Addendum 2', run: () => ask(['caldera'], 'What did Addendum 2 change?') },
    { id: 'northgate', text: <><b>Northgate</b> is due in {nd} days, <span className={styles.muted}>2 must-knows not found</span></>, label: 'Ask', aria: 'Ask about Northgate', run: () => ask(['northgate'], 'Which must-knows were not found?') },
    { id: 'durham', text: <><b>Durham</b>: {MOCK_OPEN.durham} open conflicts <span className={styles.muted}>between the RFP and the addendum</span></>, label: 'Open', aria: 'Open Durham conflicts', run: () => go('/bids/durham/conflicts') },
    { id: 'transit', text: <><b>Transit Hub CCTV</b> is still being read: <span className={styles.muted}>{READING.done} of {READING.of} documents, a few minutes left</span></>, label: '', aria: '', run: () => undefined },
  ];
  return (
    <section className={styles.brief} aria-label="While you were away">
      <div className={styles.sectionHead}>
        <h2 className={styles.h2}><Spark size={16} />While you were away</h2>
        <span className={styles.by}>Written by the assistant</span>
        <span className={styles.spacer} />
        {!ready && <span className={styles.working} role="status"><span className={styles.spin} aria-hidden />Reading what changed…</span>}
      </div>
      {!ready
        ? <div aria-hidden>{[0, 1, 2].map((i) => <div key={i} className={styles.skelRow}><div className={styles.skel} style={{ width: `${82 - i * 14}%` }} /></div>)}</div>
        : (
          <ul className={styles.briefItems}>
            {items.map((it, i) => (
              <li key={it.id} className={styles.briefItem} style={{ animationDelay: `${i * 90}ms` }}>
                <Spark size={14} />
                <span className={styles.briefText}>{it.text}</span>
                {it.label && <button type="button" className={styles.act} aria-label={it.aria} onClick={it.run}>{it.label}</button>}
              </li>
            ))}
          </ul>
        )}
      <div style={{ height: 8 }} />
    </section>
  );
}

function BidCard({ b, i, why }: { b: MockBid; i: number; why: string }) {
  const { askAbout, openBid } = useAssistant();
  const read = b.facts > 0;
  const due = dueText(b);
  const openable = !b.mock;
  const target = read ? `/bids/${b.bid_id}` : `/bids/${b.bid_id}/intake`;
  return (
    <article className={`${styles.card} ${read ? '' : styles.reading}`} style={{ animationDelay: `${i * 60}ms` }} aria-label={b.name}>
      <div className={styles.why}>{why === 'Pinned' ? <Pin /> : <Clock />}{why}</div>
      <div className={styles.top}>
        <div>
          <h3 className={styles.name}>{openable ? <Link to={target}>{b.name}</Link> : b.name}</h3>
          <div className={styles.cust}>{b.customer || 'No customer set'}</div>
        </div>
        <span className={styles.due} data-soon={due.soon}>{due.text}</span>
      </div>
      {read ? (
        <div className={styles.status}><Spark size={13} />{b.ai}</div>
      ) : (
        <div>
          <div className={styles.status}><Spark size={13} />Reading document {READING.done} of {READING.of}</div>
          <div style={{ height: 10 }} />
          <div className={styles.progress} role="progressbar" aria-label={`Reading ${b.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round((READING.done / READING.of) * 100)}><i style={{ width: `${(READING.done / READING.of) * 100}%` }} /></div>
        </div>
      )}
      <div className={styles.counts}>
        <span><b>{b.documents}</b> documents</span>
        {read && <span><b>{b.facts}</b> facts</span>}
        {read && MOCK_OPEN[b.bid_id] !== undefined && <span><b>{MOCK_OPEN[b.bid_id]}</b> open {MOCK_OPEN[b.bid_id] === 1 ? 'conflict' : 'conflicts'}</span>}
      </div>
      <div className={styles.actions}>
        <button type="button" className={styles.mini} disabled={!read} aria-label={read ? `Ask about ${b.name}` : `Ask about ${b.name} (still being read)`} title={read ? undefined : 'Still being read'} onClick={() => askAbout(b.bid_id)}>{read ? 'Ask' : 'Still being read'}</button>
        <button type="button" className={`${styles.mini} ${styles.go}`} aria-label={`Open ${b.name}`} onClick={() => openBid(b.bid_id)}>Open</button>
      </div>
    </article>
  );
}

const Pin = () => <svg width="11" height="11" viewBox="0 0 16 16" fill="currentColor" aria-hidden><path d="M8 1.5l2 4.2 4.5.6-3.3 3.1.8 4.5L8 11.6 4 13.9l.8-4.5L1.5 6.3 6 5.7z" /></svg>;
const Clock = () => <svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><circle cx="8" cy="8" r="6" /><path d="M8 4.5V8l2.2 1.5" /></svg>;

function Landing() {
  const { chips, send, busy } = useAssistant();
  const { reset } = useIntake();
  const { go } = useRoute();
  const pinned = usePinned();
  const picks = needsYou(pinned, 6);
  const more = allBids.length - picks.length;
  return (
    <div className={styles.scroll}>
      <div className={styles.wrap}>
        <div className={styles.hero}>
          <div className={styles.date}>{dayName}</div>
          <h1 className={styles.title}>Good morning. <span>What do you need to know?</span></h1>
          <div className={styles.composer}><Composer variant="hero" /></div>
          <div className={styles.pills} role="group" aria-label="Suggested questions">
            {suggestionsFor(chips, false).map((s) => <button key={s} type="button" className={styles.pill} disabled={busy} onClick={() => send(s)}>{s}</button>)}
          </div>
        </div>

        <Briefing />

        <section aria-label="Needs you">
          <div className={styles.sectionHead}>
            <h2 className={styles.h2}><Spark size={16} />Needs you</h2>
            <span className={styles.by}>Picked by the assistant: pinned first, then due within 30 days</span>
            <span className={styles.spacer} />
            <Link to="/bids" className={styles.allLink}>All {allBids.length} bids<span aria-hidden> →</span></Link>
            <button type="button" className={styles.newBid} onClick={() => { reset(); go('/bids/transit-hub-cctv/intake'); }}>New bid</button>
          </div>
          <div className={styles.grid}>{picks.map(({ bid, why }, i) => <BidCard key={bid.bid_id} b={bid} i={i} why={why} />)}</div>
          <p className={styles.more}>{more} more bids are not shown. <Link to="/bids">Browse all {allBids.length}</Link>, or ask the assistant.</p>
        </section>
      </div>
    </div>
  );
}

/** The conversation as the main stage: a centred column, the message box pinned at the bottom. */
function Stage() {
  const { goHome, clear, msgs, busy } = useAssistant();
  const log = useRef<HTMLDivElement>(null);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [msgs]);
  useEffect(() => {
    if (!busy) return;
    const t = window.setInterval(() => log.current?.scrollTo({ top: log.current.scrollHeight }), 150);
    return () => window.clearInterval(t);
  }, [busy]);
  return (
    <div className={styles.stage}>
      <div className={styles.stageBar}>
        <button type="button" className={styles.back} onClick={goHome}>
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M10 3L5 8l5 5" /></svg>Back to home
        </button>
        <span className={styles.spacer} />
        <button type="button" className={styles.back} onClick={clear}>New chat</button>
      </div>
      <div className={styles.stageLog} ref={log}><div className={styles.col}><Transcript size="lg" /></div></div>
      <div className={styles.stageFoot}><div><Composer variant="stage" /></div></div>
    </div>
  );
}

export function HomePage() {
  const { conversing } = useAssistant();
  return conversing ? <Stage /> : <Landing />;
}
