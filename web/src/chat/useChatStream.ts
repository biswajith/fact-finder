import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { streamChat } from '../api/chatQueries';
import { changed, kindsOf } from '../api/changed';
import { keys } from '../api/queries';
import type { ChatMessage, Pick } from '../lib/chatEvents';
import { useActingAs } from '../shell/useActingAs';
import { appendTurn, applyEvent, startPending, type Pending } from '../lib/chatStream';

/** Sending a message: the answer as it arrives (`pending`), and what went wrong. The stored history is refetched when the turn ends. */
export function useChatStream(bid: string) {
  const qc = useQueryClient();
  const [role] = useActingAs(); // the header's role goes with every message
  const [pending, setPending] = useState<Pending | null>(null);
  const [error, setError] = useState('');
  const abort = useRef<AbortController | null>(null);
  // A turn belongs to its bid: moving to another bid (or leaving the frame) stops it and clears what it showed.
  useEffect(() => () => { abort.current?.abort(); setPending(null); setError(''); }, [bid]);

  const send = useCallback(async (message: string, pick?: Pick) => {
    const ac = new AbortController();
    abort.current = ac;
    let state = startPending(message);
    let final: ChatMessage | null = null;
    setPending(state);
    setError('');
    try {
      await streamChat(bid, message, pick, role ?? '', (e) => {
        state = applyEvent(state, e);
        if (e.type === 'done') final = e.message;
        setPending(state);
        const kinds = kindsOf(e);
        if (kinds.length) void changed(qc, bid, kinds);
      }, ac.signal);
    } catch (e) {
      if (ac.signal.aborted) return;
      state = { ...state, error: e instanceof Error ? e.message : String(e) };
    }
    if (ac.signal.aborted) return;
    qc.setQueryData<ChatMessage[]>(keys.chat(bid), (old) => appendTurn(old ?? [], state, final, new Date().toISOString()));
    setError(state.error);
    setPending(null);
    await Promise.all([
      qc.invalidateQueries({ queryKey: keys.chat(bid) }),
      qc.invalidateQueries({ queryKey: keys.outlines(bid) }),
      ...(state.error ? [changed(qc, bid)] : []), // a failed turn may have written something it never named
    ]);
  }, [bid, qc, role]);

  return { pending, error, send, sending: pending !== null, dismiss: () => setError('') };
}
