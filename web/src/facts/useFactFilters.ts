import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router';
import { parseFilters, withParams, type FactFilters } from '../lib/factsView';

/** The filters of the facts page, kept in the URL; `set` changes some keys of it (an empty value removes one). */
export function useFactFilters() {
  const [params, setParams] = useSearchParams();
  const filters = useMemo(() => parseFilters(params), [params]);
  const set = (change: Record<string, string | undefined>, replace = true) => setParams(withParams(params, change), { replace });
  return { params, filters, set };
}

/** A text box that writes to the URL once typing pauses, so each key does not ask the server. */
export function useSearchText(filters: FactFilters, commit: (q: string) => void): [string, (q: string) => void] {
  const [text, setText] = useState(filters.q);
  useEffect(() => setText(filters.q), [filters.q]);
  useEffect(() => {
    if (text === filters.q) return;
    const t = setTimeout(() => commit(text), 250);
    return () => clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [text]);
  return [text, setText];
}
