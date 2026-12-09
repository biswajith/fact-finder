import { ActionButton, DialogContainer, Item, Picker, Text } from '@adobe/react-spectrum';
import Add from '@spectrum-icons/workflow/Add';
import ViewGrid from '@spectrum-icons/workflow/ViewGrid';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { Spark } from '../home/Spark';
import type { Card, OverviewArrangement } from '../api/types';
import { useArrange, useArrangement } from '../api/arrangementQueries';
import { useCards, useWriteAll } from '../api/cardQueries';
import { useConflicts } from '../api/conflictQueries';
import { useOverview, useOverviewLayout, useSaveLayout } from '../api/overviewQueries';
import { useStatus } from '../api/queries';
import { VIEWS, parseFilters, viewLabel, type ViewName } from '../lib/factsView';
import { openCount } from '../lib/conflictsView';
import { isLocked, lockedKeys } from '../lib/arrangementView';
import { DEFAULT_LAYOUT, cardTitle, drawn, hide, sameLayout, type Layout } from '../lib/overviewLayout';
import { cardLine, unwritten, type LiveRuns } from '../lib/cardsView';
import { tilesOf, type Tile } from '../lib/overviewView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useParam } from '../ui/useParam';
import { ArrangementBar } from './ArrangementBar';
import { CardDialog } from './CardDialog';
import { CardView, WriteAll } from './CardView';
import { LayoutEditor } from './LayoutEditor';
import { NeedsAnswer } from './NeedsAnswer';
import styles from './OverviewPage.module.css';
import { useCardStream } from './useCardStream';

/** The counts, as one bar above the cards: open conflicts and risks in their colours when there are any. */
function Counts({ tiles }: { tiles: Tile[] }) {
  const tone = (t: Tile) => (t.n === 0 ? '' : t.to.endsWith('/conflicts') ? styles.bad : t.to.includes('flag=risk') ? styles.warn : '');
  return (
    <nav className={styles.counts} aria-label="Counts">
      {tiles.map((t) => <Link key={t.label} to={t.to} className={styles.count}><span className={`${styles.n} ${tone(t)}`}>{t.n}</span><span className={styles.tl}>{t.label}</span></Link>)}
    </nav>
  );
}

/** The cards the assistant added or picked, by the arrangement's reasons. */
const byAssistantIn = (arrangement: OverviewArrangement | undefined, id: string): boolean =>
  arrangement?.planned === true && arrangement.why.some((x) => x.key === id && (x.kind === 'added' || x.kind === 'library'));

interface CardsProps {
  bid: string; layout: Layout; cards: Card[]; live: LiveRuns; arrangement: OverviewArrangement | undefined; noKey: boolean;
  onHide: (key: string) => void; onEdit: (card: Card) => void;
}

/** The cards in the bid's two columns, each column a stack of its own: a short card never leaves a gap beside a tall one. */
function Cards({ bid, layout, cards, live, arrangement, noKey, onHide, onEdit }: CardsProps) {
  const card = (key: string) => {
    const c = cards.find((x) => x.id === key);
    if (!c) return null;
    return <CardView key={key} bid={bid} card={c} live={live[key]} noKey={noKey} onHide={() => onHide(key)} onEdit={() => onEdit(c)} byAssistant={byAssistantIn(arrangement, key)} locked={isLocked(arrangement, key)} />;
  };
  const [left, right] = drawn(layout, cards);
  return (
    <div className={styles.columns}>
      <div className={styles.column}>{left.map(card)}</div>
      <div className={styles.column}>{right.map(card)}</div>
      {left.length + right.length === 0 && <p className={page.empty}>Every card is hidden. Bring one back with Customize.</p>}
    </div>
  );
}

interface HeadProps { view: ViewName; onCustomize: () => void; onAdd: () => void; layOut: { run: () => void; busy: boolean } | null }

/** The title and its buttons: the view, Add card and Customize. */
function Head({ view, onCustomize, onAdd, layOut }: HeadProps) {
  const [, setView] = useParam('view');
  return (
    <PageHead title="Overview" sub="What the documents say, in the order a bid manager needs it.">
      <Picker aria-label="Which facts" selectedKey={view} width="size-2000"
        onSelectionChange={(k) => setView(k === 'All' ? '' : String(k))}>
        {VIEWS.map((v) => <Item key={v}>{viewLabel(v)}</Item>)}
      </Picker>
      {layOut && <ActionButton isQuiet isDisabled={layOut.busy} onPress={layOut.run}><Spark size={13} /><Text>{layOut.busy ? 'Laying out…' : 'Lay out for this bid'}</Text></ActionButton>}
      <ActionButton onPress={onAdd}><Add /><Text>Add card</Text></ActionButton>
      <ActionButton onPress={onCustomize}><ViewGrid /><Text>Customize</Text></ActionButton>
    </PageHead>
  );
}

/** The cards on the Overview now, for the arrangement's reasons: which are not the standard ones, and which the assistant made. */
function shownCards(layout: Layout, cards: Card[], arrangement: OverviewArrangement) {
  return drawn(layout, cards).flat().map((key) => {
    const c = cards.find((x) => x.id === key);
    return { key, title: cardTitle(key, titlesOf(cards)), added: c?.kind !== 'system', planned: byAssistantIn(arrangement, key) };
  });
}

/** The titles the cards are named by. */
const titlesOf = (cards: Card[]) => new Map(cards.map((c): [string, string] => [c.id, c.title]));

/** The card dialog the page has open: a new card (`add`), one being edited, or none. */
type Open = { add: true } | { edit: Card } | null;

/** What the cards are drawn from: the cards, and the counts for one view of the facts. */
function useOverviewData(bid: string, view: ViewName) {
  const cards = useCards(bid);
  const overview = useOverview(bid, view);
  const conflicts = useConflicts(bid);
  return {
    cards: cards.data?.cards ?? [], busy: cards.data?.busy === true,
    tiles: overview.data ? tilesOf(bid, view, openCount(conflicts.data ?? []), overview.data.counts) : [],
    loadError: cards.error ?? overview.error,
  };
}

/** The card dialog the page has open. */
function CardDialogs({ bid, open, close }: { bid: string; open: Open; close: () => void }) {
  return (
    <DialogContainer onDismiss={close}>
      {open && <CardDialog bid={bid} card={'add' in open ? null : open.edit} close={close} />}
    </DialogContainer>
  );
}

/** The assistant's arrangement of this bid, and the one action for a bid it did not lay out. */
function useArrangementOf(bid: string, hasCards: boolean, noKey: boolean) {
  const arrangement = useArrangement(bid).data;
  const arrange = useArrange(bid);
  const layOut = arrangement?.planned === false && hasCards && !noKey ? { run: () => arrange.mutate(undefined), busy: arrange.isPending } : null;
  return { arrangement, layOut, layOutError: arrange.error };
}

interface NoticesProps { bid: string; arrangement: OverviewArrangement | undefined; shown: ReturnType<typeof shownCards>; errors: { title: string; error: unknown }[] }

/** What stands between the title and the counts: the arrangement bar and whatever failed. */
function Notices({ bid, arrangement, shown, errors }: NoticesProps) {
  return (
    <>
      {arrangement && <ArrangementBar bid={bid} arrangement={arrangement} shown={shown} />}
      {errors.map((e) => <InlineError key={e.title} title={e.title} error={e.error} />)}
    </>
  );
}

/** What the documents say, in the order a bid manager needs it. The cards are laid out per bid in two columns: drag them
 * within or across the columns, hide one and show it again, or reset to the default. */
export function OverviewPage() {
  const bid = useCurrentBid();
  const [params] = useSearchParams();
  const view = parseFilters(params).view;
  const [editing, setEditing] = useState(false);
  const [dialog, setDialog] = useState<Open>(null);
  const { cards, busy, tiles, loadError } = useOverviewData(bid.bid_id, view);
  const live = useCardStream(bid.bid_id, busy);
  const writeAll = useWriteAll(bid.bid_id);
  const noKey = useStatus().data?.has_key === false;
  const toWrite = unwritten(cards).length;
  const layoutQ = useOverviewLayout(bid.bid_id);
  const layout = layoutQ.data ?? DEFAULT_LAYOUT;
  const save = useSaveLayout(bid.bid_id);
  const { arrangement, layOut, layOutError } = useArrangementOf(bid.bid_id, cards.length > 0, noKey);
  const locked = lockedKeys(arrangement);
  const counts = <Counts tiles={tiles} />;
  const errors = [
    { title: 'The assistant could not lay out the Overview', error: layOutError },
    { title: 'Part of the overview could not be loaded', error: loadError },
    { title: 'The layout could not be saved', error: save.error },
    { title: 'The cards could not be written', error: writeAll.error },
  ].filter((e) => e.error);
  return (
    <div className={page.page}>
      {editing
        ? <LayoutEditor initial={layout} locked={locked} title={(k) => cardTitle(k, titlesOf(cards))} lineOf={(k) => { const c = cards.find((x) => x.id === k); return c ? cardLine(c) : ''; }} counts={counts}
            saved={layoutQ.data?.saved === true}
            onDone={(l) => { if (!sameLayout(l, layout)) save.mutate(l); setEditing(false); }} onCancel={() => setEditing(false)}
            onReset={() => { save.mutate(null); setEditing(false); }} />
        : <>
          <Head view={view} onCustomize={() => setEditing(true)} onAdd={() => setDialog({ add: true })} layOut={layOut} />
          <Notices bid={bid.bid_id} arrangement={arrangement} shown={arrangement ? shownCards(layout, cards, arrangement) : []} errors={errors} />
          <NeedsAnswer />
          {counts}
          <WriteAll count={toWrite} busy={writeAll.isPending} noKey={noKey} onWrite={() => writeAll.mutate()} />
          <Cards bid={bid.bid_id} layout={layout} cards={cards} live={live} arrangement={arrangement} noKey={noKey}
            onHide={(k) => save.mutate(hide(layout, k))} onEdit={(c) => setDialog({ edit: c })} />
        </>}
      <CardDialogs bid={bid.bid_id} open={dialog} close={() => setDialog(null)} />
    </div>
  );
}
