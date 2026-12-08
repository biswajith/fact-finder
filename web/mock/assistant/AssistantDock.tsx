import { useEffect, useRef } from 'react';
import { useRoute } from '../router';
import { shortName } from './bids';
import { useAssistant } from './AssistantContext';
import { Spark } from './ai';
import { Composer } from './Composer';
import { Transcript } from './Messages';
import { suggestionsFor } from './scripts';
import styles from './AssistantDock.module.css';

/** The suggested questions as pills; they change with the bids in the chat. */
export function Suggestions({ className }: { className?: string }) {
  const { chips, send, busy } = useAssistant();
  const { path } = useRoute();
  return (
    <div className={className ?? styles.sugs} role="group" aria-label="Suggested questions">
      {suggestionsFor(chips, path.endsWith('/planned')).map((s) => <button key={s} type="button" className={styles.sug} disabled={busy} onClick={() => send(s)}>{s}</button>)}
    </div>
  );
}

/** The assistant as a panel on the right of a bid, opened from "Ask" or Ctrl+K. */
export function AssistantDock() {
  const { setOpen, chips, msgs, busy, clear } = useAssistant();
  const log = useRef<HTMLDivElement>(null);
  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [msgs]);
  useEffect(() => {
    if (!busy) return;
    const t = window.setInterval(() => log.current?.scrollTo({ top: log.current.scrollHeight }), 150);
    return () => window.clearInterval(t);
  }, [busy]);
  return (
    <aside className={styles.dock} aria-label="Assistant">
      <header className={styles.head}>
        <h2 className={styles.title}><Spark size={16} />Assistant</h2>
        {msgs.length > 0 && <button type="button" className={styles.iconBtn} style={{ width: 'auto', padding: '0 10px', fontSize: 12.5 }} onClick={clear}>New chat</button>}
        <button type="button" className={styles.iconBtn} aria-label="Close the assistant" onClick={() => setOpen(false)}>
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d="M3 3l10 10M13 3L3 13" /></svg>
        </button>
      </header>
      <div className={styles.log} ref={log}>
        {msgs.length === 0 && (
          <div className={styles.empty}>
            <p className={styles.hello}>{chips.length === 0 ? <>Ask across <span>all your narrative proposals</span></> : <>Ask about <span>{chips.map(shortName).join(' and ')}</span></>}</p>
            <p className={styles.lede}>{chips.length === 0 ? 'Add a narrative proposal below to ask about its facts.' : 'I look in what was read, cite every answer and check every figure.'}</p>
            <Suggestions />
          </div>
        )}
        <Transcript size="md" />
      </div>
      <div className={styles.foot}><Composer variant="dock" /></div>
    </aside>
  );
}
