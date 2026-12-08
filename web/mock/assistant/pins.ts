import { useSyncExternalStore } from 'react';
import { allBids } from './bids';

/** Which bids are pinned: shared by the home page, the Bids list and the pickers, and kept until the page is reloaded. */
let snap: ReadonlySet<string> = new Set(allBids.filter((b) => b.pinned).map((b) => b.bid_id));
const subs = new Set<() => void>();

export function setPinned(ids: string[], on: boolean) {
  const next = new Set(snap);
  ids.forEach((id) => (on ? next.add(id) : next.delete(id)));
  snap = next;
  subs.forEach((f) => f());
}

export const usePinned = () => useSyncExternalStore((f) => { subs.add(f); return () => { subs.delete(f); }; }, () => snap);
