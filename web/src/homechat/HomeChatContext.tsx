import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { useBids } from '../api/queries';
import { askedContext, refusal, refusalMessage, type PickBid } from '../lib/homeChatView';
import { ChatDock } from '../chat/ChatDock';
import { HomeChatPanel } from './HomeChatPanel';
import { useHomeChatStream, type HomeChatStream } from './useHomeChatStream';

/** What a page may do with the Bids-page chat. */
export interface HomeChatApi {
  /** The bids the chat is about (at most 5, none being read). */
  context: string[];
  /** Add a bid to the chat; refused (with the reason shown in the bar) while it is being read, or when five are in already. */
  add: (bidId: string) => void;
  remove: (bidId: string) => void;
  /** Set the chat's bids to these (the limits apply), open the dock, and send `text` when given. */
  ask: (bidIds: string[], text?: string) => void;
  open: boolean;
  setOpen: (open: boolean) => void;
}

/** What the chat's own parts also need: the unsent message, the stream, the bids to pick from, and why the last add was refused. */
export interface HomeChatState extends HomeChatApi {
  draft: string;
  setDraft: (text: string) => void;
  /** Send the message about the bids now in the chat. */
  send: (text: string) => void;
  stream: HomeChatStream;
  bids: PickBid[] | undefined;
  nameOf: (bidId: string) => string;
  notice: string;
}

const Ctx = createContext<HomeChatState | null>(null);

/** The Bids-page chat: the bids in it, the unsent message and the answer on its way, kept while pages change. Controlled when `open` is given. */
export function HomeChatProvider({ children, open: openIn, onOpenChange }: { children: ReactNode; open?: boolean; onOpenChange?: (open: boolean) => void }) {
  const rows = useBids().data;
  const stream = useHomeChatStream();
  const [chosen, setChosen] = useState<string[]>([]);
  const [draft, setDraft] = useState('');
  const [notice, setNotice] = useState('');
  const [openOwn, setOpenOwn] = useState(false);
  const open = openIn ?? openOwn;
  const setOpen = useCallback((o: boolean) => { setOpenOwn(o); onOpenChange?.(o); }, [onOpenChange]);
  const bids = useMemo<PickBid[] | undefined>(() => rows?.map((b) => ({ bid_id: b.bid_id, name: b.name, customer: b.customer, state: b.state, pinned: b.pinned, modified: b.modified })), [rows]);
  // A bid that was deleted leaves the chat; until the list is known, nothing is dropped.
  const context = useMemo(() => (bids ? chosen.filter((id) => bids.some((b) => b.bid_id === id)) : chosen), [chosen, bids]);
  const nameOf = useCallback((id: string) => bids?.find((b) => b.bid_id === id)?.name ?? id, [bids]);

  const add = useCallback((id: string) => {
    const b = bids?.find((x) => x.bid_id === id);
    if (b && refusal(b, context)) { setNotice(refusalMessage(b, context) ?? ''); return; }
    setNotice('');
    setChosen(context.includes(id) ? context : [...context, id]);
  }, [bids, context]);
  const remove = useCallback((id: string) => { setNotice(''); setChosen(context.filter((x) => x !== id)); }, [context]);
  const { send: sendStream, sending } = stream;
  const send = useCallback((text: string) => { setNotice(''); void sendStream(text, context); }, [sendStream, context]);
  const ask = useCallback((ids: string[], text?: string) => {
    const asked = bids ? askedContext(ids, bids) : { context: [...new Set(ids)].slice(0, 5), notice: '' };
    setChosen(asked.context);
    setNotice(asked.notice);
    setOpen(true);
    if (!text) return;
    if (sending) setDraft(text); else void sendStream(text, asked.context);
  }, [bids, sending, sendStream, setOpen]);

  const state = useMemo<HomeChatState>(
    () => ({ context, add, remove, ask, open, setOpen, draft, setDraft, send, stream, bids, nameOf, notice }),
    [context, add, remove, ask, open, setOpen, draft, send, stream, bids, nameOf, notice],
  );
  return <Ctx value={state}>{children}</Ctx>;
}

/** The Bids-page chat, for the pages that open it ("Ask about this bid", the home box). */
export function useHomeChat(): HomeChatApi {
  return useHomeChatState();
}

/** The chat with everything its own parts need. */
export function useHomeChatState(): HomeChatState {
  const s = useContext(Ctx);
  if (!s) throw new Error('useHomeChat is used outside a HomeChatProvider');
  return s;
}

/** The assistant docked at the right edge of the pages outside a bid, while it is open. */
export function HomeChatDock() {
  const { open } = useHomeChatState();
  return open ? <ChatDock><HomeChatPanel /></ChatDock> : null;
}
