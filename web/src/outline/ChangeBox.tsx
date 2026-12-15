import { useState } from 'react';
import { Button, TextArea } from '@adobe/react-spectrum';
import { useSearchParams } from 'react-router';
import { useStatus } from '../api/queries';
import type { Pick } from '../lib/chatEvents';
import { changeMessage, withChatOpen } from '../lib/outlinePageView';
import { useOptionalChatStream, type ChatStream } from '../chat/ChatStreamContext';
import styles from './outline.module.css';

/** What the page does with the chat: send a message in the bid's one chat turn and open the docked chat to show it. */
export interface OutlineChat {
  say: (message: string, pick?: Pick) => void;
  openDock: () => void;
  pending: ChatStream['pending'];
  /** The error of the turn that failed, "" for none. */
  error: string;
  sending: boolean;
  noKey: boolean;
}

/** The page's chat, or null outside a bid frame (the home chat has none to dock). */
export function useOptionalOutlineChat(): OutlineChat | null {
  const stream = useOptionalChatStream();
  const [, setParams] = useSearchParams();
  const noKey = useStatus().data?.has_key === false;
  if (!stream) return null;
  const { send, sending, pending, error } = stream;
  // The address as it is now, not as this render saw it. Open already: no Back step; a message opens it in place.
  const openDock = () => { if (new URLSearchParams(window.location.search).get('chat') !== '1') setParams(() => withChatOpen(window.location.search)); };
  const say = (message: string, pick?: Pick) => { void send(message, pick); setParams(() => withChatOpen(window.location.search), { replace: true }); };
  return { say, openDock, pending, error, sending, noKey };
}

export function useOutlineChat(): OutlineChat {
  const chat = useOptionalOutlineChat();
  if (!chat) throw new Error('useOutlineChat is used outside a ChatStreamProvider');
  return chat;
}

const NO_KEY = 'No API key is set on the server, so the assistant cannot change the outline.';

/** The box to change the outline in words. `blocked` is why the outline cannot be changed now ("" when it can); `why` is said
 * under the box (empty when the page says it elsewhere). `initial` is what the box starts with. */
export function ChangeBox({ chat, blocked, why, initial = '' }: { chat: OutlineChat; blocked: boolean; why: string; initial?: string }) {
  const [text, setText] = useState(initial);
  const disabled = blocked || chat.noKey || chat.sending;
  const submit = () => { if (!disabled && text.trim()) { chat.say(changeMessage(text.trim())); setText(''); } };
  return (
    <section className={styles.box} aria-label="Change the outline">
      <h2>Change the outline</h2>
      <TextArea label="Tell the outline what to change" value={text} onChange={setText} isDisabled={disabled} width="100%" />
      <div className={styles.row}>
        {(why || chat.noKey) && <span className={styles.muted}>{chat.noKey ? NO_KEY : why}</span>}
        <Button variant="accent" isDisabled={disabled || !text.trim()} onPress={submit}>Send</Button>
      </div>
    </section>
  );
}
