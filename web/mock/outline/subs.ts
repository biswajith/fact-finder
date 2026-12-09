/** Sub-sections as the page shows them now: the stored split, or while drafting only once the part's plan has arrived. */
import { useO } from './ctx';
import { splitOf, type Part, type Split } from './data';
import { itemsOf, partPhase, type LiveState } from './replay';

export function splitFor(live: LiveState, liveOn: boolean, p: Part): Split | null {
  if (!liveOn || partPhase(live, p.key) === 'ready') return splitOf(p);
  return live.written[p.key] ? splitOf(p, itemsOf(live, p.key), []) : null;
}

export function useSplit(p: Part): Split | null {
  const { live, liveOn } = useO();
  return splitFor(live, liveOn, p);
}
