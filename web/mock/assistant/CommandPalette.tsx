import { useEffect, useRef, useState } from 'react';
import { useRoute } from '../router';
import { allBids, shortName } from './bids';
import { useAssistant } from './AssistantContext';
import { Spark } from './ai';
import { suggestionsFor } from './scripts';
import styles from './CommandPalette.module.css';

/** Ctrl+K or Cmd+K: one box, "Ask or do anything". Enter opens the assistant with the text. */
export function CommandPalette() {
  const { paletteOpen, setPaletteOpen, chips, lockedId, send, setOpen, openBid } = useAssistant();
  const { path, go } = useRoute();
  const [text, setText] = useState('');
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (paletteOpen) { setText(''); window.setTimeout(() => input.current?.focus(), 0); }
  }, [paletteOpen]);
  useEffect(() => {
    if (!paletteOpen) return;
    const on = (e: KeyboardEvent) => { if (e.key === 'Escape') setPaletteOpen(false); };
    window.addEventListener('keydown', on);
    return () => window.removeEventListener('keydown', on);
  }, [paletteOpen, setPaletteOpen]);
  if (!paletteOpen) return null;

  const where = lockedId ? shortName(lockedId) : 'your narrative proposals';
  const run = (t: string) => {
    setPaletteOpen(false);
    if (path !== '/') setOpen(true);
    if (t.trim()) send(t);
  };
  return (
    <div className={styles.scrim} onMouseDown={(e) => { if (e.target === e.currentTarget) setPaletteOpen(false); }}>
      <div className={styles.box} role="dialog" aria-label="Ask or do anything">
        <form className={styles.top} onSubmit={(e) => { e.preventDefault(); run(text); }}>
          <Spark size={18} />
          <input ref={input} className={styles.input} aria-label="Ask or do anything" placeholder={`Ask or do anything on ${where}`} value={text} onChange={(e) => setText(e.target.value)} />
        </form>
        <div className={styles.list}>
          <div className={styles.group}>Ask</div>
          {suggestionsFor(chips, path.endsWith('/planned')).map((s) => <button key={s} type="button" className={styles.item} onClick={() => run(s)}><Spark size={12} />{s}</button>)}
          <div className={styles.group}>Go to</div>
          <button type="button" className={styles.item} onClick={() => { setPaletteOpen(false); go('/'); }}>Home<small>Briefing</small></button>
          <button type="button" className={styles.item} onClick={() => { setPaletteOpen(false); go('/bids'); }}>Bids<small>All {allBids.length}</small></button>
          {allBids.filter((b) => b.facts && !b.mock).map((b) => <button key={b.bid_id} type="button" className={styles.item} onClick={() => { setPaletteOpen(false); openBid(b.bid_id); }}>{b.name}<small>{b.customer || 'Open'}</small></button>)}
        </div>
        <div className={styles.foot}><span>Enter to ask</span><span>Esc to close</span></div>
      </div>
    </div>
  );
}
