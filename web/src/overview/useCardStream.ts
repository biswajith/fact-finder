import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { streamCards } from '../api/cardQueries';
import { changed, kindsOf } from '../api/changed';
import { keys } from '../api/queries';
import { applyCardEvent, type LiveRuns } from '../lib/cardsView';

/** The cards being written now, as a live chat turn would draw them. While the card list says it is busy the page holds the server's
 *  stream open: the server replays each running card's events so far, then sends the rest as they happen; they are folded with the chat's
 *  own reducer. The list is asked again when a card changes state, and the facts the pages show when a card's run changed data. */
export function useCardStream(bid: string, busy: boolean): LiveRuns {
  const qc = useQueryClient();
  const [runs, setRuns] = useState<LiveRuns>({});
  useEffect(() => {
    if (!busy) return;
    const ac = new AbortController();
    streamCards(bid, (e) => {
      setRuns((r) => applyCardEvent(r, e));
      if (e.type === 'card') void qc.invalidateQueries({ queryKey: keys.cards(bid) });
      else {
        const kinds = kindsOf(e.event);
        if (kinds.length) void changed(qc, bid, kinds);
      }
    }, ac.signal).catch(() => undefined).finally(() => {
      if (ac.signal.aborted) return;
      setRuns({});
      void qc.invalidateQueries({ queryKey: keys.cards(bid) });
    });
    return () => { ac.abort(); setRuns({}); };
  }, [bid, busy, qc]);
  return runs;
}
