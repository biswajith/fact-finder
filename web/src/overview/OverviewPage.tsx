import { ActionButton, Button, DialogContainer, Item, Picker, ProgressCircle, Text } from '@adobe/react-spectrum';
import Add from '@spectrum-icons/workflow/Add';
import ViewGrid from '@spectrum-icons/workflow/ViewGrid';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { Spark } from '../home/Spark';
import type { Section } from '../api/blobs';
import type { OverviewArrangement, Widget } from '../api/types';
import { useArrange, useArrangement } from '../api/arrangementQueries';
import { useWidgets } from '../api/widgetQueries';
import { useConflicts } from '../api/conflictQueries';
import { useGenerate, useOverview, useOverviewLayout, useSaveLayout, useSummaries } from '../api/overviewQueries';
import { useStatus } from '../api/queries';
import { VIEWS, parseFilters, viewLabel, type ViewName } from '../lib/factsView';
import { openCount } from '../lib/conflictsView';
import { addedByAssistant, isLocked, lockedKeys } from '../lib/arrangementView';
import { DEFAULT_LAYOUT, cardTitle, drawn, hide, sameLayout, type Layout } from '../lib/overviewLayout';
import { needsWriting, tilesOf, type Tile } from '../lib/overviewView';
import { widgetPreview } from '../lib/widgetsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useParam } from '../ui/useParam';
import { ArrangementBar } from './ArrangementBar';
import { ChangesCard } from './ChangesCard';
import { LayoutEditor } from './LayoutEditor';
import styles from './OverviewPage.module.css';
import { DatesCard, SectionCard } from './SectionCard';
import { WidgetCard } from './WidgetCard';
import { AddWidgetDialog, EditWidgetDialog } from './WidgetDialogs';

/** What the summaries are doing: being written, or out of date with a button to write them. */
function SummaryStatus({ bid, sections, busy }: { bid: string; sections: Section[]; busy: boolean }) {
  const generate = useGenerate(bid);
  const noKey = useStatus().data?.has_key === false;
  if (busy) return <span className={styles.updating} role="status"><ProgressCircle size="S" isIndeterminate aria-label="Writing the summaries" />Updating the summaries</span>;
  if (!needsWriting(sections)) return null;
  return (
    <>
      <Button variant="secondary" isDisabled={noKey || generate.isPending} onPress={() => generate.mutate(undefined)} aria-label="Update the summaries">Update summaries</Button>
      {generate.isError && <InlineError title="The summaries could not be updated" error={generate.error} />}
    </>
  );
}

/** The counts, as one bar above the cards: open conflicts and risks in their colours when there are any. */
function Counts({ tiles }: { tiles: Tile[] }) {
  const tone = (t: Tile) => (t.n === 0 ? '' : t.to.endsWith('/conflicts') ? styles.bad : t.to.includes('flag=risk') ? styles.warn : '');
  return (
    <nav className={styles.counts} aria-label="Counts">
      {tiles.map((t) => <Link key={t.label} to={t.to} className={styles.count}><span className={`${styles.n} ${tone(t)}`}>{t.n}</span><span className={styles.tl}>{t.label}</span></Link>)}
    </nav>
  );
}

/** The one line a card shows while the layout is edited: enough to know which it is. */
function lineOf(key: string, sections: Section[], widgets: Widget[]): string {
  const w = widgets.find((x) => x.id === key);
  if (w) return w.shape === 'changes' && w.changes ? `${w.changes.documents} documents read · ${w.changes.moved} values moved` : widgetPreview(w);
  const s = sections.find((x) => x.key === key);
  if (!s || s.rows.length === 0) return 'Not written yet';
  return `${s.rows.length} ${key === 'dates' ? 'dates' : 'rows'} · from ${s.fact_count} facts`;
}

interface CardsProps {
  bid: string; view: ViewName; layout: Layout; sections: Section[]; widgets: Widget[]; arrangement: OverviewArrangement | undefined;
  onHide: (key: string) => void; onEdit: (w: Widget) => void;
}

/** The titles the cards are named by: the summaries' and the widgets'. */
const titlesOf = (sections: Section[], widgets: Widget[]) =>
  new Map([...sections.map((s): [string, string] => [s.key, s.title]), ...widgets.map((w): [string, string] => [w.id, w.title])]);

/** The cards in the bid's two columns, each column a stack of its own: a short card never leaves a gap beside a tall one. */
function Cards({ bid, view, layout, sections, widgets, arrangement, onHide, onEdit }: CardsProps) {
  const card = (key: string) => {
    const hideIt = () => onHide(key);
    const w = widgets.find((x) => x.id === key);
    const locked = isLocked(arrangement, key);
    if (w) {
      const byAssistant = addedByAssistant(w, arrangement?.planned ? arrangement.why : []);
      if (w.shape === 'changes') return <ChangesCard key={key} bid={bid} w={w} onHide={hideIt} byAssistant={byAssistant} locked={locked} />;
      return <WidgetCard key={key} bid={bid} w={w} onEdit={onEdit} onHide={hideIt} byAssistant={byAssistant} locked={locked} />;
    }
    const s = sections.find((x) => x.key === key);
    if (!s) return null;
    return key === 'dates' ? <DatesCard key={key} bid={bid} s={s} view={view} onHide={hideIt} locked={locked} /> : <SectionCard key={key} bid={bid} s={s} view={view} onHide={hideIt} locked={locked} />;
  };
  const [left, right] = drawn(layout, sections, widgets);
  return (
    <div className={styles.columns}>
      <div className={styles.column}>{left.map(card)}</div>
      <div className={styles.column}>{right.map(card)}</div>
      {left.length + right.length === 0 && <p className={page.empty}>Every card is hidden. Bring one back with Customize.</p>}
    </div>
  );
}

interface HeadProps { bid: string; view: ViewName; sections: Section[]; onCustomize: () => void; onAdd: () => void; layOut: { run: () => void; busy: boolean } | null }

/** The title and its buttons: the summaries, the view, Add widget and Customize. */
function Head({ bid, view, sections, onCustomize, onAdd, layOut }: HeadProps) {
  const [, setView] = useParam('view');
  const summaries = useSummaries(bid);
  return (
    <PageHead title="Overview" sub="What the documents say, in the order a bid manager needs it.">
      <SummaryStatus bid={bid} sections={sections} busy={summaries.data?.updating === true} />
      <Picker aria-label="Which facts" selectedKey={view} width="size-2000"
        onSelectionChange={(k) => setView(k === 'All' ? '' : String(k))}>
        {VIEWS.map((v) => <Item key={v}>{viewLabel(v)}</Item>)}
      </Picker>
      {layOut && <ActionButton isQuiet isDisabled={layOut.busy} onPress={layOut.run}><Spark size={13} /><Text>{layOut.busy ? 'Laying out…' : 'Lay out for this bid'}</Text></ActionButton>}
      <ActionButton onPress={onAdd}><Add /><Text>Add widget</Text></ActionButton>
      <ActionButton onPress={onCustomize}><ViewGrid /><Text>Customize</Text></ActionButton>
    </PageHead>
  );
}

/** The cards on the Overview now, for the arrangement's reasons: which are widgets, and which the assistant made. */
function shownCards(layout: Layout, sections: Section[], widgets: Widget[], arrangement: OverviewArrangement) {
  const titles = titlesOf(sections, widgets);
  return drawn(layout, sections, widgets).flat().map((key) => {
    const w = widgets.find((x) => x.id === key);
    return { key, title: cardTitle(key, titles), widget: !!w, planned: !!w && addedByAssistant(w, arrangement.why) };
  });
}

type Open = { add: true } | { edit: Widget } | null;

/** What the cards are drawn from: the summaries, the widgets, and the counts for one view of the facts. */
function useOverviewData(bid: string, view: ViewName) {
  const summaries = useSummaries(bid);
  const widgets = useWidgets(bid);
  const overview = useOverview(bid, view);
  const conflicts = useConflicts(bid);
  return {
    sections: summaries.data?.sections ?? [], widgets: widgets.data ?? [],
    tiles: overview.data ? tilesOf(bid, view, openCount(conflicts.data ?? []), overview.data.counts) : [],
    loadError: summaries.error ?? overview.error ?? widgets.error,
  };
}

/** The dialog the page has open: adding a widget, or editing one. */
function WidgetDialog({ bid, open, close }: { bid: string; open: Open; close: () => void }) {
  return (
    <DialogContainer onDismiss={close}>
      {open && ('add' in open ? <AddWidgetDialog bid={bid} close={close} /> : <EditWidgetDialog bid={bid} w={open.edit} close={close} />)}
    </DialogContainer>
  );
}

/** The assistant's arrangement of this bid, and the one action for a bid it did not lay out. */
function useArrangementOf(bid: string, hasCards: boolean) {
  const arrangement = useArrangement(bid).data;
  const arrange = useArrange(bid);
  const noKey = useStatus().data?.has_key === false;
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
  const { sections, widgets, tiles, loadError } = useOverviewData(bid.bid_id, view);
  const layoutQ = useOverviewLayout(bid.bid_id);
  const layout = layoutQ.data ?? DEFAULT_LAYOUT;
  const save = useSaveLayout(bid.bid_id);
  const { arrangement, layOut, layOutError } = useArrangementOf(bid.bid_id, sections.length > 0);
  const locked = lockedKeys(arrangement);
  const counts = <Counts tiles={tiles} />;
  const errors = [
    { title: 'The assistant could not lay out the Overview', error: layOutError },
    { title: 'Part of the overview could not be loaded', error: loadError },
    { title: 'The layout could not be saved', error: save.error },
  ].filter((e) => e.error);
  return (
    <div className={page.page}>
      {editing
        ? <LayoutEditor initial={layout} locked={locked} title={(k) => cardTitle(k, titlesOf(sections, widgets))} lineOf={(k) => lineOf(k, sections, widgets)} counts={counts}
            saved={layoutQ.data?.saved === true}
            onDone={(l) => { if (!sameLayout(l, layout)) save.mutate(l); setEditing(false); }} onCancel={() => setEditing(false)}
            onReset={() => { save.mutate(null); setEditing(false); }} />
        : <>
          <Head bid={bid.bid_id} view={view} sections={sections} onCustomize={() => setEditing(true)} onAdd={() => setDialog({ add: true })} layOut={layOut} />
          <Notices bid={bid.bid_id} arrangement={arrangement} shown={arrangement ? shownCards(layout, sections, widgets, arrangement) : []} errors={errors} />
          {counts}
          <Cards bid={bid.bid_id} view={view} layout={layout} sections={sections} widgets={widgets} arrangement={arrangement}
            onHide={(k) => save.mutate(hide(layout, k))} onEdit={(w) => setDialog({ edit: w })} />
        </>}
      <WidgetDialog bid={bid.bid_id} open={dialog} close={() => setDialog(null)} />
    </div>
  );
}
