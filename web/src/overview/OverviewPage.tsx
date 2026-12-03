import { ActionButton, Button, Item, Picker, ProgressCircle, Text } from '@adobe/react-spectrum';
import ViewGrid from '@spectrum-icons/workflow/ViewGrid';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import type { Section } from '../api/blobs';
import { useConflicts } from '../api/conflictQueries';
import { useGenerate, useOverview, useOverviewLayout, useSaveLayout, useSummaries } from '../api/overviewQueries';
import { useStatus } from '../api/queries';
import { VIEWS, parseFilters, viewLabel, type ViewName } from '../lib/factsView';
import { openCount } from '../lib/conflictsView';
import { DEFAULT_LAYOUT, TILES, cardTitle, drawn, type Layout, type LayoutCard } from '../lib/overviewLayout';
import { needsWriting, tilesOf, type Tile } from '../lib/overviewView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useParam } from '../ui/useParam';
import { EditBar, EditFrame, useDrag } from './LayoutEditor';
import styles from './OverviewPage.module.css';
import { DatesCard, SectionCard } from './SectionCard';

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
function preview(key: string, sections: Section[]): string {
  if (key === TILES) return 'Open conflicts, risks, mandatory and unclear facts';
  const s = sections.find((x) => x.key === key);
  if (!s || s.rows.length === 0) return 'Not written yet';
  return `${s.rows.length} rows from ${s.fact_count} facts`;
}

interface CardsProps { bid: string; view: ViewName; layout: Layout; sections: Section[]; tiles: Tile[]; editing: boolean; onChange: (l: Layout) => void }

/** The cards in the bid's order, each half or full width; while editing, each in a frame to drag, move, resize or hide. */
function Cards({ bid, view, layout, sections, tiles, editing, onChange }: CardsProps) {
  const drag = useDrag(layout, onChange);
  const titles = new Map(sections.map((s) => [s.key, s.title]));
  const body = (c: LayoutCard) => {
    if (c.key === TILES) return <Tiles tiles={tiles} />;
    const s = sections.find((x) => x.key === c.key);
    if (!s) return null;
    return c.key === 'dates' ? <DatesCard bid={bid} s={s} view={view} /> : <SectionCard bid={bid} s={s} view={view} />;
  };
  return (
    <div className={`${styles.grid} ${editing ? styles.editing : ''}`}>
      {drawn(layout, sections).map((c) => (
        <div key={c.key} className={c.width === 'full' ? styles.full : styles.half}>
          {editing
            ? <EditFrame card={c} layout={layout} title={cardTitle(c.key, titles)} drag={drag} onChange={onChange}>{preview(c.key, sections)}</EditFrame>
            : body(c)}
        </div>
      ))}
      {editing && layout.cards.length === 0 && <p className={page.empty}>Every card is hidden. Add one back with Add card.</p>}
    </div>
  );
}

interface HeadProps { bid: string; view: ViewName; sections: Section[]; editing: boolean; setEditing: (e: boolean) => void; onLayout: (l: Layout | null) => void }

/** The title and its buttons: the summaries, the view and Customize; while editing, the layout's own buttons. */
function Head({ bid, view, sections, editing, setEditing, onLayout }: HeadProps) {
  const [, setView] = useParam('view');
  const summaries = useSummaries(bid);
  const layoutQ = useOverviewLayout(bid);
  if (editing) {
    return (
      <PageHead title="Overview" sub="Drag the cards into the order you want. The layout is saved for this bid.">
        <EditBar layout={layoutQ.data ?? DEFAULT_LAYOUT} titles={new Map(sections.map((s) => [s.key, s.title]))} saved={layoutQ.data?.saved === true}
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
      <ActionButton onPress={() => setEditing(true)}><ViewGrid /><Text>Customize</Text></ActionButton>
    </PageHead>
  );
}

/** What the documents say, in the order a bid manager needs it. The cards are laid out per bid: drag, resize, hide, add back. */
export function OverviewPage() {
  const bid = useCurrentBid();
  const [params] = useSearchParams();
  const view = parseFilters(params).view;
  const [editing, setEditing] = useState(false);
  const summaries = useSummaries(bid.bid_id);
  const overview = useOverview(bid.bid_id, view);
  const conflicts = useConflicts(bid.bid_id);
  const layout = useOverviewLayout(bid.bid_id).data ?? DEFAULT_LAYOUT;
  const save = useSaveLayout(bid.bid_id);
  const sections = summaries.data?.sections ?? [];
  const tiles = overview.data ? tilesOf(bid.bid_id, view, openCount(conflicts.data ?? []), overview.data.counts) : [];
  const loadError = summaries.error ?? overview.error;
  return (
    <div className={page.page}>
      <Head bid={bid.bid_id} view={view} sections={sections} editing={editing} setEditing={setEditing} onLayout={(l) => save.mutate(l)} />
      {loadError && <InlineError title="Part of the overview could not be loaded" error={loadError} />}
      {save.isError && <InlineError title="The layout could not be saved" error={save.error} />}
      <Cards bid={bid.bid_id} view={view} layout={layout} sections={sections} tiles={tiles} editing={editing} onChange={(l) => save.mutate(l)} />
    </div>
  );
}
