import { type ComponentRef, type RefObject, useEffect, useRef, useState } from 'react';
import { ActionButton, Button, Content, Heading, InlineAlert, ProgressCircle, TextArea } from '@adobe/react-spectrum';
import Close from '@spectrum-icons/workflow/Close';
import { useChat, useClearChat } from '../api/chatQueries';
import type { ChatMessage, Planning } from '../lib/chatEvents';
import { useStatus } from '../api/queries';
import { InlineError } from '../ui/InlineError';
import styles from './Chat.module.css';
import type { AskActions } from './AskCard';
import { OutlineAnsweringContext, type OutlineAnswering } from './outlineAnswering';
import { ConflictRefs, Message, shownOf } from './Message';
import { PlanTray, Tools } from './PlanViews';
import { busyLabel, carriedOutPlans, planOf, type PlanShown } from '../lib/planView';
import { useChatStream } from './useChatStream';

const STARTERS = ['What are the key dates?', 'Which requirements are mandatory?', 'Do any conflicts need my choice?', 'List the facts I have changed.'];

interface Props { bid: string; draft: string; onClose: () => void }

/** What "None of these" puts in the message box, so the customer sees where to write which one they meant. */
const NONE_OF_THESE = 'None of these. I meant ';

function Composer({ disabled, sending, draft, box, none, onSend }: { disabled: boolean; sending: boolean; draft: string; box: RefObject<ComponentRef<typeof TextArea> | null>; none: number; onSend: (t: string) => void }) {
  const [input, setInput] = useState(draft);
  useEffect(() => {
    if (!none) return;
    setInput(NONE_OF_THESE);
    const frame = requestAnimationFrame(() => { // once the box holds the text: the cursor goes after it
      const el = box.current?.getInputElement();
      el?.focus();
      el?.setSelectionRange(NONE_OF_THESE.length, NONE_OF_THESE.length);
    });
    return () => cancelAnimationFrame(frame);
  }, [none, box]);
  const submit = () => { if (input.trim() && !sending && !disabled) { onSend(input.trim()); setInput(''); } };
  return (
    <div className={styles.form}>
      {disabled && (
        <InlineAlert variant="notice">
          <Heading>Chat is switched off</Heading>
          <Content>No API key is set on the server, so the assistant cannot answer. You can still read and edit facts.</Content>
        </InlineAlert>
      )}
      <TextArea ref={box} label="Message" value={input} onChange={setInput} isDisabled={disabled} width="100%"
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

/** The last message when it is a plan the assistant waits on, with the plan as the tray shows it. */
function waitingPlan(messages: ChatMessage[] | undefined, pending: unknown): { m: ChatMessage; plan: PlanShown; planning: Planning } | null {
  const last = messages?.[messages.length - 1];
  if (pending || last?.role !== 'assistant' || last.planning?.status !== 'awaiting_approval') return null;
  const plan = planOf(last.text, last.planning);
  return plan ? { m: last, plan, planning: last.planning } : null;
}

/** A loaded chat with nothing in it and no answer on its way. */
const isEmpty = (messages: ChatMessage[] | undefined, pending: unknown): boolean => messages !== undefined && messages.length === 0 && !pending;

function Failure({ error, onDismiss }: { error: string; onDismiss: () => void }) {
  if (!error) return null;
  return <div role="alert"><InlineError title="The assistant could not answer" error={error} /><Button variant="secondary" isQuiet onPress={onDismiss}>Dismiss</Button></div>;
}

/** The conversation: stored messages, the answer arriving, and what went wrong. A plan waiting for a yes is in the tray, not here. */
function Conversation({ bid, chat, noKey, waiting, onNone }: { bid: string; chat: ReturnType<typeof useChatStream>; noKey: boolean; waiting: ChatMessage | null; onNone: () => void }) {
  const history = useChat(bid);
  const { pending, error, send, dismiss } = chat;
  const log = useRef<HTMLDivElement>(null);
  const messages = history.data ?? [];
  const carried = carriedOutPlans(messages);
  /** What a card under message `i` can do: it can be answered only while it is the last message and nothing is on its way. Afterwards the
   *  option picked is the one whose label the next message says (a typed answer picks none). */
  const asking = (i: number): AskActions => {
    const ask = messages[i].ask;
    const next = messages[i + 1];
    const picked = next?.role === 'user' ? ask?.options.find((o) => o.label === next.text)?.id ?? null : null;
    return { live: i === messages.length - 1 && !pending && !noKey, picked, onNone, onPick: (o) => { if (ask) void send(o.label, { choice: { ask_id: ask.ask_id, option: o.id } }); } };
  };
  const answering: OutlineAnswering = { live: !pending && !noKey, onNone, onPick: (label, outline_choice) => void send(label, { outline_choice }) };
  useEffect(() => { if (log.current) log.current.scrollTop = log.current.scrollHeight; }, [messages.length, pending]);
  return (
    <OutlineAnsweringContext value={answering}>
    <div className={styles.log} role="log" aria-live="polite" ref={log}>
      {history.isError && <InlineError title="The chat could not be loaded" error={history.error} />}
      {messages.map((m, i) => carried.has(m.id) ? null : <Message key={m.id} bid={bid} m={shownOf(m)} waiting={m === waiting} asking={m.ask ? asking(i) : undefined} onMore={i === messages.length - 1 && !pending && !noKey ? (t) => void send(t) : undefined} />)}
      {pending && <PendingAnswer bid={bid} p={pending} />}
      <Failure error={error} onDismiss={dismiss} />
      {isEmpty(history.data, pending) && <Starters disabled={noKey} onSend={(t) => void send(t)} />}
    </div>
    </OutlineAnsweringContext>
  );
}

/** The chat of a bid: the conversation, and the box to write in. */
export function ChatPanel({ bid, draft, onClose }: Props) {
  const history = useChat(bid);
  const status = useStatus();
  const clear = useClearChat(bid);
  const chat = useChatStream(bid);
  const box = useRef<ComponentRef<typeof TextArea>>(null);
  const [none, setNone] = useState(0); // "None of these" clicks: each fills the message box again
  const noKey = status.data !== undefined && !status.data.has_key;
  const waiting = waitingPlan(history.data, chat.pending);
  return (
    <aside className={styles.root} aria-label="Chat">
      <header className={styles.head}>
        <h2 className={styles.title}>Ask about this bid</h2>
        <div className={styles.headActions}>
          <Button variant="secondary" isQuiet isDisabled={chat.sending || !history.data?.length || clear.isPending} onPress={() => clear.mutate()}>Clear chat</Button>
          <ActionButton isQuiet aria-label="Close the chat" onPress={onClose}><Close /></ActionButton>
        </div>
      </header>
      <Conversation bid={bid} chat={chat} noKey={noKey} waiting={waiting?.m ?? null} onNone={() => setNone((n) => n + 1)} />
      {waiting && <PlanTray key={waiting.m.id} bid={bid} plan={waiting.plan} planning={waiting.planning} disabled={chat.sending || noKey} onSend={(t) => void chat.send(t)} />}
      <Composer key={draft} box={box} none={none} disabled={noKey} sending={chat.sending} draft={draft} onSend={(t) => void chat.send(t)} />
    </aside>
  );
}

/** Shown until the turn ends: a spinner and what the turn is doing now, so a long wait never looks like a stopped chat. */
function Busy({ label }: { label: string }) {
  return (
    <div className={styles.busy} role="status" aria-label="The chat is working">
      <ProgressCircle isIndeterminate size="S" aria-label="Working" />
      <span>{label}</span>
    </div>
  );
}

/** The latest line a long tool says about its work, announced politely as it changes. */
function Progress({ progress }: { progress: { name: string; text: string } }) {
  return <div className={styles.busy} role="status" aria-live="polite" aria-label="Progress">{progress.name === 'outline' ? `Making the outline: ${progress.text}` : progress.text}</div>;
}

function PendingAnswer({ bid, p }: { bid: string; p: NonNullable<ReturnType<typeof useChatStream>['pending']> }) {
  const speaking = p.text !== '' || p.planning !== null;
  return (
    <>
      <Message bid={bid} m={{ role: 'user', text: p.user, tools: [], conflictIds: [], planning: null }} />
      {speaking
        ? <Message bid={bid} m={{ role: 'assistant', text: p.text, tools: p.tools, conflictIds: p.conflictIds, planning: p.planning, streaming: true }} />
        : <div className={styles.msg}><Tools tools={p.tools} /><ConflictRefs ids={p.conflictIds} /></div>}
      <Busy label={busyLabel(p.text, p.planning, p.tools)} />
      {p.progress && <Progress progress={p.progress} />}
    </>
  );
}
