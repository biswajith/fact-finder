import { useId, useImperativeHandle, useState, type KeyboardEvent, type Ref } from 'react';
import { LIMIT_MESSAGE, MAX_CONTEXT, rankForPicker, refusal, type PickBid } from '../lib/homeChatView';
import styles from './Picker.module.css';

/** What the box that holds the picker's keyboard focus (the search box, or the message box for an `@name`) hands its keys to. */
export interface PickerKeys { onKeyDown: (e: KeyboardEvent) => boolean }

const GROUP_LABEL = { Pinned: 'Pinned', Recent: 'Recent', All: 'All narrative proposals' } as const;

/**
 * The narrative proposals to add, as a listbox: pinned first, then recent, then the rest, about eight rows visible and the rest by
 * scrolling. A row that cannot be added (still being read, already in the chat, or five are in) is disabled and says why. The arrow
 * keys, Enter and Home/End work from the box that has focus, through `keys`.
 */
export function BidPicker({ bids, context, query, label, onPick, keys }: { bids: PickBid[]; context: string[]; query: string; label: string; onPick: (bidId: string) => void; keys?: Ref<PickerKeys> }) {
  const uid = useId();
  const rows = rankForPicker(bids, query);
  const enabled = rows.filter((r) => !refusal(r.bid, context)).map((r) => r.bid.bid_id);
  const [picked, setPicked] = useState('');
  const active = enabled.includes(picked) ? picked : enabled[0];
  const optionId = (id: string) => `${uid}-${id}`;
  const move = (by: number) => setPicked(enabled[Math.min(enabled.length - 1, Math.max(0, enabled.indexOf(active ?? '') + by))]);
  useImperativeHandle(keys, () => ({
    onKeyDown: (e) => {
      if (e.nativeEvent instanceof KeyboardEvent && e.nativeEvent.isComposing) return false;
      if (enabled.length === 0) return false;
      if (e.key === 'ArrowDown') move(1);
      else if (e.key === 'ArrowUp') move(-1);
      else if (e.key === 'Enter' && active) onPick(active);
      else return false;
      e.preventDefault();
      return true;
    },
  }));
  return (
    <div className={styles.list} role="listbox" aria-label={label}>
      {rows.length === 0 && <p className={styles.noMatch}>No narrative proposal matches.</p>}
      {rows.map(({ group, bid }, i) => {
        const head = i === 0 || rows[i - 1].group !== group;
        const why = refusal(bid, context);
        return (
          <div key={bid.bid_id} role="presentation">
            {head && <div className={styles.group} role="presentation">{GROUP_LABEL[group]}</div>}
            <div
              id={optionId(bid.bid_id)} role="option" aria-selected={bid.bid_id === active} aria-disabled={why !== null}
              className={styles.row} data-active={bid.bid_id === active} data-disabled={why !== null}
              ref={(el) => { if (el && bid.bid_id === active && picked) el.scrollIntoView?.({ block: 'nearest' }); }}
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => { if (!why) onPick(bid.bid_id); }}
            >
              <span className={styles.name}>{bid.name}</span>
              <small>{why === LIMIT_MESSAGE ? `Up to ${MAX_CONTEXT} at once` : why ?? (bid.customer || 'No customer set')}</small>
            </div>
          </div>
        );
      })}
    </div>
  );
}
