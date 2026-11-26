import { Button, Item, Picker, ProgressCircle } from '@adobe/react-spectrum';
import { Link, useSearchParams } from 'react-router';
import type { Section } from '../api/blobs';
import { useConflicts } from '../api/conflictQueries';
import { useGenerate, useOverview, useSummaries } from '../api/overviewQueries';
import { useStatus } from '../api/queries';
import { VIEWS, parseFilters, viewLabel } from '../lib/factsView';
import { openCount } from '../lib/conflictsView';
import { cardsOf, needsWriting, tilesOf } from '../lib/overviewView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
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

/** What the documents say, in the order a bid manager needs it: tiles, the key dates, then a card for each part. */
export function OverviewPage() {
  const bid = useCurrentBid();
  const [params, setParams] = useSearchParams();
  const view = parseFilters(params).view;
  const summaries = useSummaries(bid.bid_id);
  const overview = useOverview(bid.bid_id, view);
  const conflicts = useConflicts(bid.bid_id);
  const sections = summaries.data?.sections ?? [];
  const dates = sections.find((s) => s.key === 'dates');
  const tiles = overview.data ? tilesOf(bid.bid_id, view, openCount(conflicts.data ?? []), overview.data.counts) : [];
  return (
    <div className={page.page}>
      <PageHead title="Overview" sub="What the documents say, in the order a bid manager needs it.">
        <SummaryStatus bid={bid.bid_id} sections={sections} busy={summaries.data?.updating === true} />
        <Picker aria-label="Which facts" selectedKey={view} width="size-2000"
          onSelectionChange={(k) => setParams(k === 'All' ? {} : { view: String(k) }, { replace: true })}>
          {VIEWS.map((v) => <Item key={v}>{viewLabel(v)}</Item>)}
        </Picker>
      </PageHead>
      {(summaries.isError || overview.isError) && <InlineError title="Part of the overview could not be loaded" error={summaries.error ?? overview.error} />}
      <div className={styles.tiles}>
        {tiles.map((t) => <Link key={t.label} to={t.to} className={styles.tile}><span className={styles.n}>{t.n}</span><span className={styles.tl}>{t.label}</span></Link>)}
      </div>
      {dates && <DatesCard bid={bid.bid_id} s={dates} view={view} />}
      <div className={styles.grid}>{cardsOf(sections).map((s) => <SectionCard key={s.key} bid={bid.bid_id} s={s} view={view} />)}</div>
    </div>
  );
}
