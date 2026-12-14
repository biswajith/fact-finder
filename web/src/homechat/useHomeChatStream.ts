import { useCallback, useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { homeChatKey, streamHomeChat } from '../api/homeChatQueries';
import { useActingAs } from '../shell/useActingAs';
import type { HomeMessage } from '../api/types';
import type { ChatMessage } from '../lib/chatEvents';
import { appendTurn, applyEvent, startPending, type Pending } from '../lib/chatStream';
import type { HomeStep } from '../lib/homeChatView';

/** The answer on its way: the bid chat's pending turn, the bids it is about, and the lookups with the bid each was made in. */
export interface HomePending { turn: Pending; context: string[]; steps: HomeStep[] }

/** Sending a message of the Bids-page chat: the answer as it arrives, and what went wrong. The stored messages are read again when the turn ends. */
export function useHomeChatStream() {
  const qc = useQueryClient();
  const [role] = useActingAs(); // the header's role goes with every message
  const [pending, setPending] = useState<HomePending | null>(null);
  const [error, setError] = useState('');
  const abort = useRef<AbortController | null>(null);
  useEffect(() => () => abort.current?.abort(), []);

  const send = useCallback(async (message: string, context: string[]) => {
    const ac = new AbortController();
    abort.current = ac;
    let turn = startPending(message);
    let steps: HomeStep[] = [];
    let final: ChatMessage | null = null;
    const show = () => setPending({ turn, context, steps });
    show();
    setError('');
    try {
      await streamHomeChat(message, context, role ?? '', (e) => {
        turn = applyEvent(turn, e);
        if (e.type === 'tool') steps = [...steps, { name: e.name, label: e.label, ok: e.ok, bid: e.bid }];
        if (e.type === 'done') final = e.message;
        show();
      }, ac.signal);
    } catch (e) {
      if (ac.signal.aborted) return;
      turn = { ...turn, error: e instanceof Error ? e.message : String(e) };
    }
    if (ac.signal.aborted) return;
    const now = new Date().toISOString();
    qc.setQueryData<HomeMessage[]>(homeChatKey, (old) => {
      const before = old ?? [];
      return [...before, ...appendTurn([], turn, final, now).map((m): HomeMessage => ({ ...m, context }))];
    });
    setError(turn.error);
    setPending(null);
    await qc.invalidateQueries({ queryKey: homeChatKey });
  }, [qc, role]);

  return { pending, error, send, sending: pending !== null, dismiss: () => setError('') };
}

export type HomeChatStream = ReturnType<typeof useHomeChatStream>;
