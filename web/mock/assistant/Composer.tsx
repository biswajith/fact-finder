import { useEffect, useMemo, useRef, useState } from 'react';
import { allBids, rankForPicker, shortName, type MockBid } from './bids';
import { useAssistant } from './AssistantContext';
import { Pop } from './ai';
import { usePinned } from './pins';
import styles from './Composer.module.css';

const LOCK_TIP = 'This chat is about the bid you are in';

const Lock = () => <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden><rect x="3" y="7" width="10" height="7" rx="2" /><path d="M5.5 7V5a2.5 2.5 0 0 1 5 0v2" /></svg>;
const Plus = () => <svg width="12" height="12" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden><path d="M8 3v10M3 8h10" /></svg>;
const Cross = () => <svg width="9" height="9" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d="M3 3l10 10M13 3L3 13" /></svg>;
const Up = () => <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M8 13V3M3.5 7.5L8 3l4.5 4.5" /></svg>;
const Funnel = () => <svg width="11" height="11" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M2 3h12L9.5 8.5V13l-3-1.5V8.5z" /></svg>;

const modeLine = (n: number, locked?: string) =>
  n === 0 ? 'Questions across all your narrative proposals · read only' : n === 1 ? (locked === 'durham' || !locked ? `Can look up and change ${shortName(locked ?? 'durham')}'s facts` : `Can look up ${shortName(locked)}'s facts`) : 'Compares narrative proposals · read only';

/** The list of bids to add: pinned and recent first, a search box, about eight rows visible and the rest by scrolling. */
function PickList({ rows, can, why, onPick, label }: { rows: { group: string; bid: MockBid }[]; can: (id: string) => boolean; why: (b: MockBid) => string; onPick: (id: string) => void; label: string }) {
  let last = '';
  return (
    <div className={styles.rows} role="list" aria-label={label}>
      {rows.length === 0 && <p className={styles.noMatch}>No narrative proposal matches.</p>}
      {rows.map(({ group, bid: b }) => {
        const head = group !== last;
        last = group;
        return (
          <div key={b.bid_id} role="listitem">
            {head && <div className={styles.group}>{group === 'All' ? 'All narrative proposals' : group}</div>}
            <button type="button" disabled={!can(b.bid_id)} aria-label={`Add ${b.name}`} onClick={() => onPick(b.bid_id)}>
              <span className={styles.nm}>{b.name}</span><small>{why(b)}</small>
            </button>
          </div>
        );
      })}
    </div>
  );
}

/** The one message box: context chips inside it at the top left, the text, and send. Home, the conversation stage, the dock and the Bids list's one-line version all use it. */
export function Composer({ variant, placeholder, scope }: { variant: 'hero' | 'stage' | 'dock' | 'line'; placeholder?: string; scope?: string }) {
  const { chips, lockedId, addBid, removeBid, max, draft, setDraft, send, busy, focusTick, setOpen } = useAssistant();
  const pinned = usePinned();
  const area = useRef<HTMLTextAreaElement>(null);
  const [find, setFind] = useState('');
  useEffect(() => { if (focusTick) area.current?.focus(); }, [focusTick]);
  useEffect(() => {
    const a = area.current;
    if (!a || variant === 'line') return;
    a.style.height = 'auto';
    a.style.height = `${Math.min(a.scrollHeight, 180)}px`;
  }, [draft, variant]);

  const full = chips.length >= max;
  const at = /(^|\s)@(\S*)$/.exec(draft);
  const mentions = useMemo(() => (at ? rankForPicker(pinned, at[2]) : []), [at, pinned]);
  const picker = useMemo(() => rankForPicker(pinned, find), [pinned, find]);
  const can = (id: string) => !!allBids.find((b) => b.bid_id === id)?.facts && !chips.includes(id) && chips.length < max;
  const why = (b: MockBid) => !b.facts ? 'Still being read' : chips.includes(b.bid_id) ? 'Already in the chat' : full ? `Up to ${max} at once` : b.customer || 'No customer set';
  const pick = (id: string) => { addBid(id); setDraft(draft.replace(/(^|\s)@\S*$/, '$1')); area.current?.focus(); };
  const submit = () => { if (draft.trim() && !busy) { send(draft); if (variant === 'line') setOpen(true); } };
  const ph = placeholder ?? (variant === 'line' && !chips.length ? 'Ask about these bids…' : chips.length ? `Ask about ${chips.map(shortName).join(' and ')}, or type @ to add a narrative proposal` : 'Ask, or type @ to add a narrative proposal');

  return (
    <div className={`${styles.box} ${styles[variant]}`}>
      <div className={styles.ctx} role="group" aria-label="Narrative proposals in this chat">
        {chips.length === 0 && (scope
          ? <span className={styles.scope}><Funnel />{scope}</span>
          : <span className={styles.none}>No narrative proposal in context</span>)}
        {chips.map((id) => id === lockedId ? (
          <span key={id} className={`${styles.chip} ${styles.locked}`} title={LOCK_TIP} aria-label={`${shortName(id)}, locked. ${LOCK_TIP}`}><Lock />{shortName(id)}</span>
        ) : (
          <span key={id} className={styles.chip} aria-label={`${shortName(id)} in the chat`}>
            @{shortName(id)}
            <button type="button" className={styles.x} aria-label={`Remove ${shortName(id)} from the chat`} onClick={() => removeBid(id)}><Cross /></button>
          </span>
        ))}
        <Pop label="Narrative proposals you can add" up={variant === 'stage' || variant === 'dock'} trigger={({ toggle }) => (
          <button type="button" className={styles.add} onClick={() => { setFind(''); toggle(); }} disabled={full} aria-label="Add narrative proposal" aria-describedby={full ? 'add-reason' : undefined}><Plus />Add narrative proposal</button>
        )}>
          {(close) => (
            <div className={styles.menu}>
              <input className={styles.find} type="search" autoFocus aria-label="Search narrative proposals" placeholder="Search by name or customer" value={find} onChange={(e) => setFind(e.target.value)} />
              <PickList rows={picker} can={can} why={why} label="Narrative proposals" onPick={(id) => { addBid(id); close(); area.current?.focus(); }} />
            </div>
          )}
        </Pop>
        {full && <span id="add-reason" className={styles.full}>Up to {max} narrative proposals at once: each one adds its own lookups.</span>}
      </div>
      {at && (
        <div className={styles.mentions} aria-label="Narrative proposals to add" data-down={variant === 'hero' || variant === 'line'}>
          <PickList rows={mentions} can={can} why={why} label="Narrative proposals" onPick={pick} />
        </div>
      )}
      <textarea
        ref={area}
        className={styles.input}
        aria-label="Message"
        rows={1}
        value={draft}
        placeholder={ph}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }}
      />
      <div className={styles.foot}>
        <p className={styles.mode} data-testid="mode-line">{modeLine(chips.length, lockedId ?? chips[0])}</p>
        <span className={styles.hint}><kbd>Enter</kbd> to send</span>
        <button type="button" className={styles.send} aria-label="Send" disabled={!draft.trim() || busy} onClick={submit}><Up /></button>
      </div>
    </div>
  );
}
