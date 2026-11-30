import { useEffect, useRef, useState } from 'react';
import { ActionButton, Button, Content, Heading, InlineAlert, TextArea } from '@adobe/react-spectrum';
import Close from '@spectrum-icons/workflow/Close';
import { useChat, useClearChat } from '../api/chatQueries';
import type { ChatMessage } from '../lib/chatEvents';
import { useStatus } from '../api/queries';
import { InlineError } from '../ui/InlineError';
import styles from './Chat.module.css';
import { ConflictRefs, Message, Tools, shownOf } from './Message';
import { PlanReply } from './PlanCard';
import { useChatStream } from './useChatStream';

const STARTERS = ['What are the key dates?', 'Which requirements are mandatory?', 'Do any conflicts need my choice?', 'List the facts I have changed.'];

interface Props { bid: string; draft: string; onClose: () => void }

function Composer({ disabled, sending, draft, onSend }: { disabled: boolean; sending: boolean; draft: string; onSend: (t: string) => void }) {
  const [input, setInput] = useState(draft);
  const submit = () => { if (input.trim() && !sending && !disabled) { onSend(input.trim()); setInput(''); } };
  return (
    <div className={styles.form}>
      {disabled && (
        <InlineAlert variant="notice">
          <Heading>Chat is switched off</Heading>
          <Content>No API key is set on the server, so the assistant cannot answer. You can still read and edit facts.</Content>
        </InlineAlert>
      )}
      <TextArea label="Message" value={input} onChange={setInput} isDisabled={disabled} width="100%"
        onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); } }} />
      <div className={styles.formRow}>
        <span className={styles.hint}>Enter sends, Shift+Enter adds a line.</span>
        <Button variant="accent" isDisabled={disabled || sending || !input.trim()} onPress={submit}>{sending ? 'Sending...' : 'Send'}</Button>
      </div>
    </div>
  );
}

function Starters({ disabled, onSend }: { disabled: boolean; onSend: (t: string) => void }) {
  return (
    <div className={styles.msg}>
      <div>Ask about this bid or tell me what to correct. For example:</div>
      <div className={styles.starters}>{STARTERS.map((s) => <Button key={s} variant="secondary" isQuiet isDisabled={disabled} onPress={() => onSend(s)}>{s}</Button>)}</div>
    </div>
  );
}

/** The last message when it is a plan the assistant waits on. */
function waitingPlan(messages: ChatMessage[]): ChatMessage | null {
  const last = messages[messages.length - 1];
  return last?.role === 'assistant' && last.planning?.status === 'awaiting_approval' ? last : null;
}

/** A loaded chat with nothing in it and no answer on its way. */
const isEmpty = (messages: ChatMessage[] | undefined, pending: unknown): boolean => messages !== undefined && messages.length === 0 && !pending;

function Failure({ error, onDismiss }: { error: string; onDismiss: () => void }) {
  if (!error) return null;
  return <div role="alert"><InlineError title="The assistant could not answer" error={error} /><Button variant="secondary" isQuiet onPress={onDismiss}>Dismiss</Button></div>;
}

/** The conversation: stored messages, a plan waiting for a yes, the answer arriving, and what went wrong. */
function Transcript({ bid, chat, noKey }: { bid: string; chat: ReturnType<typeof useChatStream>; noKey: boolean }) {
  const history = useChat(bid);
  const { pending, error, send, sending, dismiss } = chat;
  const log = useRef<HTMLDivElement>(null);
  const messages = history.data ?? [];
  const waiting = pending ? null : waitingPlan(messages);
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; }, [messages.length, pending]);
  return (
    <div className={styles.log} role="log" aria-live="polite" ref={log}>
      {history.isError && <InlineError title="The chat could not be loaded" error={history.error} />}
      {messages.map((m) => <Message key={m.id} bid={bid} m={shownOf(m)} />)}
      {waiting?.planning && <PlanReply key={waiting.id} planning={waiting.planning} disabled={sending || noKey} onSend={(t) => void send(t)} />}
      {pending && <PendingAnswer bid={bid} p={pending} />}
      <Failure error={error} onDismiss={dismiss} />
      {isEmpty(history.data, pending) && <Starters disabled={noKey} onSend={(t) => void send(t)} />}
    </div>
  );
}

/** The chat of a bid: the conversation, and the box to write in. */
export function ChatPanel({ bid, draft, onClose }: Props) {
  const history = useChat(bid);
  const status = useStatus();
  const clear = useClearChat(bid);
  const chat = useChatStream(bid);
  const noKey = status.data !== undefined && !status.data.has_key;
  return (
    <aside className={styles.root} aria-label="Chat">
      <header className={styles.head}>
        <h2 className={styles.title}>Ask about this bid</h2>
        <div className={styles.headActions}>
          <Button variant="secondary" isQuiet isDisabled={chat.sending || !history.data?.length || clear.isPending} onPress={() => clear.mutate()}>Clear chat</Button>
          <ActionButton isQuiet aria-label="Close the chat" onPress={onClose}><Close /></ActionButton>
        </div>
      </header>
      <Transcript bid={bid} chat={chat} noKey={noKey} />
      <Composer key={draft} disabled={noKey} sending={chat.sending} draft={draft} onSend={(t) => void chat.send(t)} />
    </aside>
  );
}

function PendingAnswer({ bid, p }: { bid: string; p: NonNullable<ReturnType<typeof useChatStream>['pending']> }) {
  const speaking = p.text !== '' || p.planning !== null;
  return (
    <>
      <Message bid={bid} m={{ role: 'user', text: p.user, tools: [], conflictIds: [], planning: null }} />
      {speaking
        ? <Message bid={bid} m={{ role: 'assistant', text: p.text, tools: p.tools, conflictIds: p.conflictIds, planning: p.planning, streaming: true }} />
        : <div className={styles.msg}><Tools tools={p.tools} /><div className={styles.small}>Working...</div><ConflictRefs ids={p.conflictIds} /></div>}
    </>
  );
}
