import { useEffect, useState } from 'react';
import { useFacts } from '../api/factQueries';
import { serverQuery, withoutReplaced, type FactFilters } from '../lib/factsView';

const PAGE = 60;

/** The list the page draws: the server's items (60 at a time), minus the replaced facts unless they are asked for. */
export function useFactsList(bid: string, filters: FactFilters) {
  const [shown, setShown] = useState(PAGE);
  const filterKey = serverQuery(filters);
  useEffect(() => setShown(PAGE), [filterKey]);
  const list = useFacts(bid, serverQuery(filters, shown));
  const raw = list.data?.items ?? [];
  return {
    list,
    items: filters.showReplaced ? raw : withoutReplaced(raw),
    replacedCount: raw.reduce((n, it) => n + it.facts.filter((f) => f.flags.includes('replaced')).length, 0),
    more: raw.length >= shown,
    showMore: () => setShown((n) => n + PAGE),
  };
}
