import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from 'react';
import { useChatStream } from './useChatStream';

/** The one chat turn of a bid: what is on its way, what went wrong, and how to send. */
export type ChatStream = ReturnType<typeof useChatStream>;

const ChatStreamContext = createContext<ChatStream | null>(null);

/** Holds the chat stream of a bid for the whole frame, so the docked chat and any page that sends a message share one turn,
 *  one progress log and one plan tray. A turn runs on when the dock is closed. */
export function ChatStreamProvider({ bid, children }: { bid: string; children: ReactNode }) {
  const stream = useChatStream(bid);
  const [held, setHeld] = useState({ bid, text: '', asked: 0 });
  const set = useCallback((text: string) => setHeld((h) => ({ ...h, bid, text })), [bid]); // stable, so an effect may list it
  const ask = useCallback((text: string) => setHeld((h) => ({ bid, text, asked: h.asked + 1 })), [bid]);
  const text = held.bid === bid ? held.text : '';
  const draft = useMemo<ChatDraft>(() => ({ text, set, ask, asked: held.asked }), [text, set, ask, held.asked]);
  return <ChatStreamContext value={stream}><ChatDraftContext value={draft}>{children}</ChatDraftContext></ChatStreamContext>;
}

/** The message typed in the box and not sent yet. It is kept by the bid frame, so it survives a change of page, the chat closing
 *  and the chat being docked by the Facts page instead of the frame. */
interface ChatDraft {
  text: string; set: (text: string) => void;
  /** Put a message in the box for the reader to finish (not sent); the box takes the cursor when the chat is open. */
  ask: (text: string) => void;
  /** How many times `ask` was called: the box takes the cursor each time it grows. */
  asked: number;
}

const ChatDraftContext = createContext<ChatDraft | null>(null);

/** The unsent message of the bid frame this is drawn in. */
export function useChatDraft(): ChatDraft {
  const draft = useContext(ChatDraftContext);
  if (!draft) throw new Error('useChatDraft is used outside a ChatStreamProvider');
  return draft;
}

/** The chat stream of the bid frame this is drawn in. */
export function useSharedChatStream(): ChatStream {
  const stream = useContext(ChatStreamContext);
  if (!stream) throw new Error('useSharedChatStream is used outside a ChatStreamProvider');
  return stream;
}

/** The chat stream of the bid frame, or null outside one (the home chat). */
export function useOptionalChatStream(): ChatStream | null {
  return useContext(ChatStreamContext);
}
