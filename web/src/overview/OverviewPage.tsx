import { ActionButton, Button, DialogContainer, Item, Picker, ProgressCircle, Text } from '@adobe/react-spectrum';
import Add from '@spectrum-icons/workflow/Add';
import ViewGrid from '@spectrum-icons/workflow/ViewGrid';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import type { Section } from '../api/blobs';
import type { Widget } from '../api/types';
import { useWidgets } from '../api/widgetQueries';
import { useConflicts } from '../api/conflictQueries';
import { useGenerate, useOverview, useOverviewLayout, useSaveLayout, useSummaries } from '../api/overviewQueries';
import { useStatus } from '../api/queries';
import { VIEWS, parseFilters, viewLabel, type ViewName } from '../lib/factsView';
import { openCount } from '../lib/conflictsView';
import { DEFAULT_LAYOUT, TILES, cardTitle, drawn, type Layout, type LayoutCard } from '../lib/overviewLayout';
import { needsWriting, tilesOf, type Tile } from '../lib/overviewView';
import { widgetPreview } from '../lib/widgetsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useParam } from '../ui/useParam';
import { EditBar, EditFrame, useDrag } from './LayoutEditor';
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

function Tiles({ tiles }: { tiles: Tile[] }) {
  return (
    <div className={styles.tiles}>
      {tiles.map((t) => <Link key={t.label} to={t.to} className={styles.tile}><span className={styles.n}>{t.n}</span><span className={styles.tl}>{t.label}</span></Link>)}
    </div>
  );
}

/** What a card says while the layout is edited: enough to know which it is, short enough to drag. */
function preview(key: string, sections: Section[], widgets: Widget[]): string {
  if (key === TILES) return 'Open conflicts, risks, mandatory and unclear facts';
  const w = widgets.find((x) => x.id === key);
  if (w) return widgetPreview(w);
  const s = sections.find((x) => x.key === key);
  if (!s || s.rows.length === 0) return 'Not written yet';
  return `${s.rows.length} rows from ${s.fact_count} facts`;
}

interface CardsProps {
  bid: string; view: ViewName; layout: Layout; sections: Section[]; widgets: Widget[]; tiles: Tile[]; editing: boolean;
  onChange: (l: Layout) => void; onEdit: (w: Widget) => void;
}

/** The titles the layout editor gives the cards: the summaries' and the widgets'. */
const titlesOf = (sections: Section[], widgets: Widget[]) =>
  new Map([...sections.map((s): [string, string] => [s.key, s.title]), ...widgets.map((w): [string, string] => [w.id, w.title])]);

/** The cards in the bid's order, each half or full width; while editing, each in a frame to drag, move, resize or hide. */
function Cards({ bid, view, layout, sections, widgets, tiles, editing, onChange, onEdit }: CardsProps) {
  const drag = useDrag(layout, onChange);
  const titles = titlesOf(sections, widgets);
  const body = (c: LayoutCard) => {
    if (c.key === TILES) return <Tiles tiles={tiles} />;
    const w = widgets.find((x) => x.id === c.key);
    if (w) return <WidgetCard bid={bid} w={w} onEdit={onEdit} />;
    const s = sections.find((x) => x.key === c.key);
    if (!s) return null;
    return c.key === 'dates' ? <DatesCard bid={bid} s={s} view={view} /> : <SectionCard bid={bid} s={s} view={view} />;
  };
  return (
    <div className={`${styles.grid} ${editing ? styles.editing : ''}`}>
      {drawn(layout, sections, widgets).map((c) => (
        <div key={c.key} className={c.width === 'full' ? styles.full : styles.half}>
          {editing
            ? <EditFrame card={c} layout={layout} title={cardTitle(c.key, titles)} drag={drag} onChange={onChange}>{preview(c.key, sections, widgets)}</EditFrame>
            : body(c)}
        </div>
      ))}
      {editing && layout.cards.length === 0 && <p className={page.empty}>Every card is hidden. Add one back with Add card.</p>}
    </div>
  );
}

interface HeadProps {
  bid: string; view: ViewName; sections: Section[]; widgets: Widget[]; editing: boolean; setEditing: (e: boolean) => void;
  onLayout: (l: Layout | null) => void; onAdd: () => void;
}

/** The title and its buttons: the summaries, the view, Add widget and Customize; while editing, the layout's own buttons. */
function Head({ bid, view, sections, widgets, editing, setEditing, onLayout, onAdd }: HeadProps) {
  const [, setView] = useParam('view');
  const summaries = useSummaries(bid);
  const layoutQ = useOverviewLayout(bid);
  if (editing) {
    return (
      <PageHead title="Overview" sub="Drag the cards into the order you want. The layout is saved for this bid.">
        <EditBar layout={layoutQ.data ?? DEFAULT_LAYOUT} titles={titlesOf(sections, widgets)} saved={layoutQ.data?.saved === true}
          onChange={onLayout} onReset={() => onLayout(null)} onDone={() => setEditing(false)} />
      </PageHead>
    );
  }
  return (
    <PageHead title="Overview" sub="What the documents say, in the order a bid manager needs it.">
      <SummaryStatus bid={bid} sections={sections} busy={summaries.data?.updating === true} />
      <Picker aria-label="Which facts" selectedKey={view} width="size-2000"
        onSelectionChange={(k) => setView(k === 'All' ? '' : String(k))}>
        {VIEWS.map((v) => <Item key={v}>{viewLabel(v)}</Item>)}
      </Picker>
      <ActionButton onPress={onAdd}><Add /><Text>Add widget</Text></ActionButton>
      <ActionButton onPress={() => setEditing(true)}><ViewGrid /><Text>Customize</Text></ActionButton>
    </PageHead>
  );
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

/** What the documents say, in the order a bid manager needs it. The cards are laid out per bid: drag, resize, hide, add back. */
export function OverviewPage() {
  const bid = useCurrentBid();
  const [params] = useSearchParams();
  const view = parseFilters(params).view;
  const [editing, setEditing] = useState(false);
  const [dialog, setDialog] = useState<Open>(null);
  const { sections, widgets, tiles, loadError } = useOverviewData(bid.bid_id, view);
  const layout = useOverviewLayout(bid.bid_id).data ?? DEFAULT_LAYOUT;
  const save = useSaveLayout(bid.bid_id);
  return (
    <div className={page.page}>
      <Head bid={bid.bid_id} view={view} sections={sections} widgets={widgets} editing={editing} setEditing={setEditing}
        onLayout={(l) => save.mutate(l)} onAdd={() => setDialog({ add: true })} />
      {loadError && <InlineError title="Part of the overview could not be loaded" error={loadError} />}
      {save.isError && <InlineError title="The layout could not be saved" error={save.error} />}
      <Cards bid={bid.bid_id} view={view} layout={layout} sections={sections} widgets={widgets} tiles={tiles} editing={editing}
        onChange={(l) => save.mutate(l)} onEdit={(w) => setDialog({ edit: w })} />
      <WidgetDialog bid={bid.bid_id} open={dialog} close={() => setDialog(null)} />
    </div>
  );
}
