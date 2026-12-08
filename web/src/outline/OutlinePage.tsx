// The bid's latest response outline in full (DECISIONS: slice 3): change it in words, see the customer's instructions and withdraw
// one, answer its open questions, and read every part with its items and plan. Every change is a chat message in the bid's one chat
// turn, shown in the docked chat and, while it runs, live on the page; nothing here changes the outline itself.
import { useState } from 'react';
import { AlertDialog, Button, Content, DialogContainer, Disclosure, DisclosurePanel, DisclosureTitle, Heading, InlineAlert, ProgressCircle } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useClearOutline, useLatestOutline } from '../api/outlineQueries';
import type { OutlineItem, OutlinePage as Outline } from '../api/types';
import type { OutlineAnswering } from '../chat/outlineAnswering';
import { OutlineQuestions } from '../chat/OutlineQuestions';
import { conflictLine, conflictLink, countsLine } from '../lib/outlineView';
import { MAKE_MESSAGE, dueLine, factIdsByLabel, groupedParts, instructionState, madeLine, withdrawMessage } from '../lib/outlinePageView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { ChangeBox, useOutlineChat, type OutlineChat } from './ChangeBox';
import { LabelFacts } from './Labels';
import { OutlineLive } from './OutlineLive';
import { Block, ItemRow, PartSection } from './PartSection';
import styles from './OutlinePage.module.css';

export function OutlinePage() {
  const bid = useCurrentBid().bid_id;
  const outline = useLatestOutline(bid);
  const chat = useOutlineChat();
  if (outline.isPending) return <div className={page.center}><ProgressCircle isIndeterminate aria-label="Loading the outline" /></div>;
  if (outline.isError) return <div className={page.page}><PageHead title="Response outline" /><InlineError title="The outline could not be loaded" error={outline.error} /></div>;
  if (!outline.data) return <NoOutline bid={bid} chat={chat} />;
  return <Shown bid={bid} o={outline.data} chat={chat} />;
}

function NoOutline({ bid, chat }: { bid: string; chat: OutlineChat }) {
  return (
    <div className={page.page}>
      <PageHead title="Response outline" />
      <div className={page.empty}>
        <p>No outline has been made for this bid yet.</p>
        <Button variant="accent" isDisabled={chat.noKey || chat.sending} onPress={() => chat.say(MAKE_MESSAGE)}>Make the outline</Button>
      </div>
      <OutlineLive bid={bid} pending={chat.pending} error={chat.error} fallback="Making the outline" centre />
    </div>
  );
}

function Shown({ bid, o, chat }: { bid: string; o: Outline; chat: OutlineChat }) {
  const blocked = o.editable !== '';
  const live = o.answerable && !chat.sending && !chat.noKey;
  const answering: OutlineAnswering | null = o.answerable ? { live, onNone: chat.openDock, onPick: (label, outline_choice) => chat.say(label, { outline_choice }) } : null;
  // While a turn builds the outline again, its draft (in the live view) stands in for the stored outline's parts until the turn ends.
  const drafting = (chat.pending?.build?.parts.length ?? 0) > 0;
  return (
    <LabelFacts bid={bid} ids={factIdsByLabel(o)}>
      <div className={page.page}>
        <PageHead title="Response outline" sub={`${madeLine(o.created, o.about)} · ${countsLine(o.counts)}`}>
          <ClearButton bid={bid} sending={chat.sending} />
        </PageHead>
        {o.stale && (
          <InlineAlert variant="notice" UNSAFE_className={styles.alert}>
            <Heading>The bid has changed since this outline was made.</Heading>
            <Content>Make it again from the chat; your instructions are applied again.</Content>
          </InlineAlert>
        )}
        <ChangeBox chat={chat} blocked={blocked} why={o.stale ? '' : o.editable} />
        <OutlineLive bid={bid} pending={chat.pending} error={chat.error} fallback="Changing the outline" />
        <Instructions o={o} chat={chat} blocked={blocked} />
        <OutlineQuestions outlineId={o.id} questions={o.questions} answers={o.answers} answering={answering} level={2} />
        <Block title="Open conflicts" count={o.conflicts.length} level={2}>
          {o.conflicts.map((c) => <li key={c.id}>{conflictLine(c, o.parts)} <Link to={conflictLink(bid, c.id)}>Open in Conflicts</Link></li>)}
        </Block>
        {!drafting && <Body o={o} />}
      </div>
    </LabelFacts>
  );
}

/** The stored outline's body: packaging and sending, the parts under their volume, and the items outside the parts. */
function Body({ o }: { o: Outline }) {
  return (
    <>
      {(o.due || o.sending.length > 0) && (
        <section className={styles.block} aria-label="Packaging and sending">
          <h2>Packaging and sending</h2>
          {o.due && <p>{dueLine(o.due)}</p>}
          {o.sending.length > 0 && <ul>{o.sending.map((x) => <ItemRow key={x.label} x={x} />)}</ul>}
        </section>
      )}
      {groupedParts(o.parts, o.groups).map(({ group, parts }) => (
        <section key={group?.key ?? ''} className={styles.group} aria-label={group?.title ?? 'Parts'}>
          <h2>{group?.title ?? 'Parts'}</h2>
          {group && group.rules.length > 0 && (
            <div className={styles.block}>
              <p>Applies to all of {group.title}:</p>
              <ul>{group.rules.map((x) => <ItemRow key={x.label} x={x} />)}</ul>
            </div>
          )}
          {parts.map((p) => <PartSection key={p.key} p={p} parts={o.parts} />)}
        </section>
      ))}
      <Block title="Applies to the whole response" count={o.whole.length} level={2}>{o.whole.map((x) => <ItemRow key={x.label} x={x} />)}</Block>
      <Block title="Scored across the whole response" count={o.whole_criteria.length} level={2}>{o.whole_criteria.map((x) => <ItemRow key={x.label} x={x} />)}</Block>
      <Fold title="Left out" items={o.left_out} />
      <Fold title="Needs no response, for you to check" items={o.no_response} />
      <Fold title="Not scoring criteria" items={o.not_criteria} />
      <Fold title="Not placed" items={o.not_placed} />
    </>
  );
}

/** Clears the bid's outlines after a yes, so the outline can be made again; the facts and the chat stay. */
function ClearButton({ bid, sending }: { bid: string; sending: boolean }) {
  const [asking, setAsking] = useState(false);
  const clear = useClearOutline(bid);
  return (
    <>
      <Button variant="secondary" isQuiet isDisabled={sending || clear.isPending} onPress={() => setAsking(true)}>Clear the outline</Button>
      {clear.isError && <InlineError title="The outline could not be cleared" error={clear.error} />}
      <DialogContainer onDismiss={() => setAsking(false)}>
        {asking && (
          <AlertDialog title="Clear the outline?" variant="destructive" primaryActionLabel="Clear" cancelLabel="Cancel" onPrimaryAction={() => clear.mutate()}>
            The outline, its answers and your instructions for it will be removed. The facts and the chat are not touched.
          </AlertDialog>
        )}
      </DialogContainer>
    </>
  );
}

/** The customer's instructions, each with what became of it and what it changed, and a button to withdraw one still standing. */
function Instructions({ o, chat, blocked }: { o: Outline; chat: OutlineChat; blocked: boolean }) {
  if (!o.instructions.length) return null;
  return (
    <section className={styles.block} aria-label="Your instructions">
      <h2>Your instructions</h2>
      <table className={styles.table}>
        <thead><tr><th>ID</th><th>Your words</th><th>State</th><th>What it changed</th><th><span className={styles.hidden}>Withdraw</span></th></tr></thead>
        <tbody>
          {o.instructions.map((i) => (
            <tr key={i.id}>
              <td>{i.id}</td>
              <td>{i.words}</td>
              <td>{instructionState(i)}</td>
              <td>{i.did.length ? <ul>{i.did.map((d) => <li key={d}>{d}</li>)}</ul> : null}</td>
              <td>
                {i.state !== 'withdrawn' && (
                  <Button variant="secondary" isQuiet isDisabled={blocked || chat.noKey || chat.sending} onPress={() => chat.say(withdrawMessage(i))}>Withdraw</Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

/** A folded list of items with the reason each is where it is; left out when empty. */
function Fold({ title, items }: { title: string; items: OutlineItem[] }) {
  if (!items.length) return null;
  return (
    <Disclosure isQuiet UNSAFE_className={styles.fold}>
      <DisclosureTitle>{title} ({items.length})</DisclosureTitle>
      <DisclosurePanel><ul>{items.map((x) => <ItemRow key={x.label} x={x} />)}</ul></DisclosurePanel>
    </Disclosure>
  );
}
