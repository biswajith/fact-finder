import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';

/**
 * Whether the assistant is open, kept across the pages of a bid. Links to other pages drop the query string, so when the
 * path changes and `chat=1` is gone, the assistant stays open (no unmount, so the unsent message survives) and `chat=1` is put
 * back, replacing the entry so Back does not bounce. Closing it changes only the query, so a close on a page stays closed.
 */
export function useChatOpen() {
  const { pathname, search } = useLocation();
  const navigate = useNavigate();
  const inUrl = new URLSearchParams(search).get('chat') === '1';
  const [last, setLast] = useState({ pathname, open: inUrl });
  const restore = !inUrl && last.open && last.pathname !== pathname;
  // What the URL said last is state, brought up to date while rendering (not in an effect), except while `chat=1` is being put back.
  if (!restore && (last.pathname !== pathname || last.open !== inUrl)) setLast({ pathname, open: inUrl });
  useEffect(() => {
    if (!restore) return;
    const params = new URLSearchParams(search);
    params.set('chat', '1');
    void navigate({ pathname, search: `?${params}` }, { replace: true });
  }, [restore, pathname, search, navigate]);
  return inUrl || restore;
}
