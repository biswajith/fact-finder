// One Overview card, whatever it asks: the shell every card is drawn in, with the chat's own markdown as its body (so its table, chart,
// calendar, summary and source lines draw as they do in the chat), the progress of a card being written as a live chat turn draws it, a chip
// for waiting, writing, out of date or failed, and one footer line. The outline card is the one mirror: the chat's outline block.
import { Button } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useWriteCard } from '../api/cardQueries';
import type { Card } from '../api/types';
import { Busy, Progress } from '../chat/Working';
import { ChatMarkdown } from '../chat/Markdown';
import { OutlineBlock } from '../chat/OutlineBlock';
import { Tools } from '../chat/PlanViews';
import { chipOf, closedLine, conflictChip, footParts, type LiveRun } from '../lib/cardsView';
import { currentLine } from '../lib/chatStream';
import { busyLabel } from '../lib/planView';
import { Chip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import styles from './CardView.module.css';
import { AddedBadge, CheckedText, LockHint, OverviewCard, footLink, hideAction, type MenuAction } from './OverviewCard';

interface Props {
  bid: string; card: Card; live?: LiveRun; open: boolean; onToggle: () => void; onHide: () => void; onEdit: () => void;
  onAsk: () => void; onMove: (dir: 'up' | 'down') => void; first: boolean; last: boolean; flash?: boolean;
  byAssistant?: boolean; locked?: boolean; noKey?: boolean;
}

/** The card's menu entries for Move up and Move down: off at the first and the last card of the column. */
const moveActions = (title: string, onMove: Props['onMove'], first: boolean, last: boolean): MenuAction[] => [
  { key: 'up', label: 'Move up', name: `Move ${title} up`, run: () => onMove('up'), disabled: first },
  { key: 'down', label: 'Move down', name: `Move ${title} down`, run: () => onMove('down'), disabled: last },
];

/** What a card being written shows so far: the tools it ran, its words as they arrive, and what a running tool is doing now. */
function Writing({ bid, run }: { bid: string; run: LiveRun | undefined }) {
  const p = run?.pending;
  const now = p ? currentLine(p) : null;
  return (
    <div className={styles.writing}>
      {p && <Tools tools={p.tools} />}
      {p && p.text.trim() && <ChatMarkdown bid={bid} text={p.text} streaming />}
      <Busy label={p ? busyLabel(p.text, p.planning, p.tools) : 'Waiting to be written…'} />
      {now && <Progress progress={now} />}
    </div>
  );
}

function Failed({ card, write }: { card: Card; write: () => void }) {
  return (
    <div className={styles.error} role="alert">
      <span>{card.error || 'It could not be written.'}</span>
      <Button variant="secondary" onPress={write}>Write again</Button>
    </div>
  );
}

/** A card waiting or being written: what the run shows so far (an earlier answer, dimmed, while it only waits). */
function Pending({ bid, card, live }: { bid: string; card: Card; live?: LiveRun }) {
  if (card.state === 'queued' && card.answer) return <div className={styles.dim}><ChatMarkdown bid={bid} text={card.answer} /></div>;
  return <Writing bid={bid} run={card.state === 'running' ? live : undefined} />;
}

function Unwritten({ write, noKey }: { write: () => void; noKey: boolean }) {
  return (
    <div className={styles.empty}>
      <p>Not written yet.</p>
      <Button variant="secondary" isDisabled={noKey} onPress={write}>Write</Button>
    </div>
  );
}

function Body({ bid, card, live, write, noKey }: { bid: string; card: Card; live?: LiveRun; write: () => void; noKey: boolean }) {
  if (card.state === 'queued' || card.state === 'running') return <Pending bid={bid} card={card} live={live} />;
  if (!card.answer) return card.state === 'failed' ? <Failed card={card} write={write} /> : <Unwritten write={write} noKey={noKey} />;
  return (
    <>
      {card.state === 'failed' && <Failed card={card} write={write} />}
      <div className={card.state === 'stale' ? styles.dim : undefined}><ChatMarkdown bid={bid} text={card.answer} /></div>
      {card.unchecked.length > 0 && <p className={styles.unchecked}>Not checked against a fact: {card.unchecked.join(' · ')}</p>}
    </>
  );
}

/** The outline card: the chat's outline block of the latest outline, or a line saying there is none. */
function Mirror({ bid, card }: { bid: string; card: Card }) {
  const o = card.outline;
  if (!o || o.state === 'missing') return <p className={styles.empty}>No outline yet.</p>;
  return <div className={o.state === 'stale' ? styles.dim : undefined}><OutlineBlock bid={bid} outlineId={o.outline_id} /></div>;
}

function Foot({ card }: { card: Card }) {
  const parts = footParts(card);
  return (
    <>
      {parts.map((p, i) => <span key={i}>{i > 0 && '· '}{p}</span>)}
      {card.answer && card.state !== 'queued' && card.state !== 'running' && <CheckedText unchecked={card.unchecked.length} what="line" />}
    </>
  );
}

const mirrorFoot = (card: Card) => {
  const o = card.outline;
  if (!o || o.state === 'missing') return 'Made from the outline page';
  return `${o.parts.length} parts${o.made ? ` · made ${o.made.slice(0, 10)}` : ''}`;
};

type Shell = Omit<Props, 'live' | 'noKey' | 'onEdit'>;

/** The outline card: the chat's outline block in the shell; it can be hidden, never written. */
function MirrorCard({ bid, card, open, onToggle, onHide, onAsk, onMove, first, last, flash, byAssistant = false, locked = false }: Shell) {
  const stale = card.outline?.state === 'stale';
  return (
    <OverviewCard id={card.id} title={card.title} open={open} onToggle={onToggle} line={closedLine(card)} flash={flash} onAsk={onAsk} actions={[...moveActions(card.title, onMove, first, last), hideAction(onHide, locked)]} meta={mirrorFoot(card)}
      status={<>{byAssistant && <AddedBadge />}{locked && <LockHint />}{stale && <Chip tone="warn" title="The facts changed after this outline was made">Out of date</Chip>}</>}
      link={<Link className={footLink} to={`/bids/${bid}/outline`}>Open the outline</Link>}>
      <Mirror bid={bid} card={card} />
    </OverviewCard>
  );
}

/** The header's status: that the assistant added it, that it is always shown, and the card's state. */
function Status({ bid, card, byAssistant, locked }: { bid: string; card: Card; byAssistant: boolean; locked: boolean }) {
  const chip = chipOf(card);
  const conflict = conflictChip(bid, card);
  return (
    <>
      {byAssistant && <AddedBadge />}{locked && <LockHint />}
      {chip && <Chip tone={chip.tone} title={chip.title}>{chip.label}</Chip>}
      {conflict && <Link to={conflict.to} className={styles.chipLink}><Chip tone="info" title="Open the conflict">{conflict.label}</Chip></Link>}
    </>
  );
}

export function CardView(props: Props) {
  const { bid, card, live, onHide, onEdit, onMove, first, last, byAssistant = false, locked = false, noKey = false } = props;
  const write = useWriteCard(bid);
  if (card.kind === 'mirror') return <MirrorCard {...props} />;
  const busy = card.state === 'queued' || card.state === 'running';
  const run = () => write.mutate(card.id);
  const actions: MenuAction[] = [{ key: 'edit', label: 'Edit', run: onEdit }, { key: 'write', label: 'Write again', run, disabled: busy || noKey || write.isPending }, ...moveActions(card.title, onMove, first, last), hideAction(onHide, locked)];
  return (
    <OverviewCard id={card.id} title={card.title} open={props.open} onToggle={props.onToggle} line={closedLine(card)} flash={props.flash} onAsk={props.onAsk} actions={actions} meta={<Foot card={card} />}
      status={<Status bid={bid} card={card} byAssistant={byAssistant} locked={locked} />}>
      <Body bid={bid} card={card} live={live} write={run} noKey={noKey} />
      {write.isError && <InlineError title="The card could not be written" error={write.error} />}
    </OverviewCard>
  );
}

/** The page-level button when several cards have no answer: one request writes them all. */
export function WriteAll({ count, busy, noKey, onWrite }: { count: number; busy: boolean; noKey: boolean; onWrite: () => void }) {
  if (count < 2) return null;
  return (
    <div className={styles.bar}>
      <Button variant="accent" isDisabled={busy || noKey} onPress={onWrite}>{`Write the cards (${count})`}</Button>
      {noKey && <span>Writing needs a model key.</span>}
    </div>
  );
}
