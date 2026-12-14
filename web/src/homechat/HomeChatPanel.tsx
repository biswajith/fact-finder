import { useEffect, useRef, useState } from 'react';
import { ActionButton, Button } from '@adobe/react-spectrum';
import Close from '@spectrum-icons/workflow/Close';
import type { HomePending } from './useHomeChatStream';
import { useClearHomeChat, useHomeMessages } from '../api/homeChatQueries';
import type { HomeMessage } from '../api/types';
import { useStatus } from '../api/queries';
import { Busy, Progress } from '../chat/Working';
import { currentLine } from '../lib/chatStream';
import { dividerBefore, startersFor, workLine, type HomeStep } from '../lib/homeChatView';
import { InlineError } from '../ui/InlineError';
import chat from '../chat/Chat.module.css';
import { Approvals } from './Approvals';
import { useHomeChatState } from './HomeChatContext';
import { HomeComposer } from './HomeComposer';
import { HomeMarkdown } from './HomeMarkdown';
import styles from './HomeChat.module.css';

const Chevron = () => <svg className={styles.chev} width="10" height="10" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M6 3l5 5-5 5" /></svg>;

/** "Looked in Durham and Caldera · 14 lookups": opens into the lookups, in order. */
function WorkLine({ steps, running }: { steps: HomeStep[]; running?: boolean }) {
  const { nameOf } = useHomeChatState();
  const [open, setOpen] = useState(false);
  const line = workLine(steps, nameOf, running);
  if (!line) return null;
  return (
    <div className={styles.work}>
      <button type="button" className={styles.workBtn} aria-expanded={open} onClick={() => setOpen(!open)}>{line}<Chevron /></button>
      {open && (
        <ol className={styles.steps} aria-label="Lookups">
          {steps.map((s, i) => <li key={i}>{s.ok ? '✓' : '✕'} {s.bid ? `${nameOf(s.bid)}: ` : ''}{s.label}{s.ok ? '' : ' (failed)'}</li>)}
        </ol>
      )}
    </div>
  );
}

function Turn({ m, streaming }: { m: Pick<HomeMessage, 'role' | 'text' | 'tools'> & { context?: string[] }; streaming?: boolean }) {
  if (m.role === 'user') return <div className={styles.user}>{m.text}</div>;
  return (
    <div className={styles.bot}>
      <WorkLine steps={(m.tools ?? []) as HomeStep[]} running={streaming} />
      {m.text.trim() && <HomeMarkdown text={m.text} bids={m.context ?? []} streaming={streaming} />}
    </div>
  );
}

function Starters({ disabled }: { disabled: boolean }) {
  const { context, send, nameOf } = useHomeChatState();
  const names = context.map(nameOf);
  return (
    <div className={styles.empty}>
      <p className={styles.hello}>{names.length === 0 ? 'Ask across all your narrative proposals.' : `Ask about ${names.join(' and ')}.`}</p>
      <p className={styles.lede}>{names.length === 0 ? 'Add a narrative proposal below to ask about its facts.' : 'I look in what was read and cite what I find. I cannot change anything here.'}</p>
      <div className={styles.starters} role="group" aria-label="Suggested questions">
        {startersFor(context.length).map((s) => <Button key={s} variant="secondary" isQuiet isDisabled={disabled} onPress={() => send(s)}>{s}</Button>)}
      </div>
    </div>
  );
}

const Divider = ({ text }: { text: string | null }) => (text ? <div className={styles.divider} role="separator" aria-label={text}><span>{text}</span></div> : null);

/** The answer on its way: what was asked, the lookups so far and the words that have come. */
function Arriving({ pending, lead }: { pending: HomePending; lead: string | null }) {
  const now = currentLine(pending.turn);
  return (
    <div className={styles.item}>
      <Divider text={lead} />
      <Turn m={{ role: 'user', text: pending.turn.user }} />
      <div className={styles.bot}>
        <WorkLine steps={pending.steps} running />
        {pending.turn.text.trim() && <HomeMarkdown text={pending.turn.text} bids={pending.context} streaming />}
      </div>
      <Busy label={pending.steps.length ? 'Looking things up' : 'Thinking'} />
      {now && <Progress progress={now} />}
    </div>
  );
}

/** The conversation: stored messages with a divider where the bids change, and the answer arriving. */
function Conversation({ noKey }: { noKey: boolean }) {
  const history = useHomeMessages();
  const { stream, nameOf } = useHomeChatState();
  const { pending, error, dismiss } = stream;
  const log = useRef<HTMLDivElement>(null);
  const messages = history.data ?? [];
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; }, [messages.length, pending]);
  const all = pending ? [...messages, { context: pending.context }] : messages;
  return (
    <div className={chat.log} role="log" aria-live="polite" ref={log}>
      {history.isError && <InlineError title="The chat could not be loaded" error={history.error} />}
      {messages.map((m, i) => (
        <div key={m.id} className={styles.item}>
          <Divider text={m.role === 'user' ? dividerBefore(all, i, nameOf) : null} />
          <Turn m={m} />
        </div>
      ))}
      {pending && <Arriving pending={pending} lead={dividerBefore(all, messages.length, nameOf)} />}
      {error && (
        <div role="alert">
          <InlineError title="The assistant could not answer" error={error} />
          <Button variant="secondary" isQuiet onPress={dismiss}>Dismiss</Button>
        </div>
      )}
      {history.data !== undefined && messages.length === 0 && !pending && !error && <Starters disabled={noKey} />}
    </div>
  );
}

/** The assistant of the pages outside a bid: read only, its own conversation, about the bids chosen in the box. */
export function HomeChatPanel() {
  const { setOpen, stream } = useHomeChatState();
  const history = useHomeMessages();
  const clear = useClearHomeChat();
  const status = useStatus();
  const noKey = status.data !== undefined && !status.data.has_key;
  return (
    <aside className={chat.root} aria-label="Chat">
      <header className={chat.head}>
        <h2 className={chat.title}>Assistant</h2>
        <div className={chat.headActions}>
          <Button variant="secondary" isQuiet isDisabled={stream.sending || !history.data?.length || clear.isPending} onPress={() => clear.mutate()}>Clear</Button>
          <ActionButton isQuiet aria-label="Close the chat" onPress={() => setOpen(false)}><Close /></ActionButton>
        </div>
      </header>
      <Approvals />
      <Conversation noKey={noKey} />
      <HomeComposer />
    </aside>
  );
}
