import { useEffect, useId, useRef, useState } from 'react';
import { LIMIT_MESSAGE, MAX_CONTEXT } from '../lib/homeChatView';
import { BidPicker, type PickerKeys } from './BidPicker';
import { useHomeChatState } from './HomeChatContext';
import styles from './Picker.module.css';

/** The narrative proposals the chat is about, inside the box above the message: a chip for each with a way to remove it, and "Add narrative proposal". */
export function ContextBar({ onPicked, up = true }: { onPicked?: () => void; up?: boolean }) {
  const { context, add, remove, bids, nameOf, notice } = useHomeChatState();
  const [open, setOpen] = useState(false);
  const [find, setFind] = useState('');
  const wrap = useRef<HTMLSpanElement>(null);
  const keys = useRef<PickerKeys>(null);
  const reason = useId();
  const full = context.length >= MAX_CONTEXT;
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => { if (!wrap.current?.contains(e.target as Node)) setOpen(false); };
    document.addEventListener('mousedown', down);
    return () => document.removeEventListener('mousedown', down);
  }, [open]);
  const close = () => { setOpen(false); setFind(''); };
  return (
    <div className={styles.bar} role="group" aria-label="Narrative proposals in this chat">
      {context.length === 0 && <span className={styles.none}>No narrative proposal in context</span>}
      {context.map((id) => (
        <span key={id} className={styles.chip} aria-label={`${nameOf(id)} in the chat`}>
          @{nameOf(id)}
          <button type="button" className={styles.x} aria-label={`Remove ${nameOf(id)} from the chat`} onClick={() => remove(id)}>
            <svg width="9" height="9" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d="M3 3l10 10M13 3L3 13" /></svg>
          </button>
        </span>
      ))}
      <span className={styles.pop} ref={wrap}>
        <button type="button" className={styles.add} aria-haspopup="dialog" aria-expanded={open} disabled={full} aria-describedby={full ? reason : undefined} onClick={() => (open ? close() : setOpen(true))}>
          <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><path d="M8 3v10M3 8h10" /></svg>
          Add narrative proposal
        </button>
        {open && bids && (
          <div className={styles.panel} role="dialog" aria-label="Narrative proposals you can add" data-up={up} onKeyDown={(e) => { if (e.key === 'Escape') close(); }}>
            <input
              className={styles.find} type="search" autoFocus aria-label="Search narrative proposals" placeholder="Search by name or customer"
              value={find} onChange={(e) => setFind(e.target.value)}
              onKeyDown={(e) => { keys.current?.onKeyDown(e); }}
            />
            <BidPicker bids={bids} context={context} query={find} label="Narrative proposals" keys={keys} onPick={(id) => { add(id); close(); onPicked?.(); }} />
          </div>
        )}
      </span>
      <span id={reason} className={styles.reason} role="status">{notice || (full ? LIMIT_MESSAGE : '')}</span>
    </div>
  );
}
