// The "What changed" widget: a count the code builds from the Changes page (documents read, values moved, values kept), and
// a link to the page. Nothing is written for it, so it has no write, edit or "how this is made".
import { Link } from 'react-router';
import { useRemoveWidget } from '../api/widgetQueries';
import type { Widget } from '../api/types';
import { InlineError } from '../ui/InlineError';
import { AddedBadge, LockHint, OverviewCard, footLink, hideAction } from './OverviewCard';
import styles from './WidgetCard.module.css';

interface Props { bid: string; w: Widget; onHide: () => void; byAssistant: boolean; locked: boolean }

export function ChangesCard({ bid, w, onHide, byAssistant, locked }: Props) {
  const remove = useRemoveWidget(bid);
  const c = w.changes;
  return (
    <OverviewCard title={w.title} status={<>{byAssistant && <AddedBadge />}{locked && <LockHint />}</>}
      actions={[hideAction(onHide, locked), { key: 'remove', label: 'Remove from this bid', run: () => remove.mutate(w.id) }]}
      meta={<span>Counted from the Changes page</span>}
      link={<Link className={footLink} to={`/bids/${bid}/changes`}>Open the Changes page</Link>}>
      {remove.error && <InlineError title="That did not work" error={remove.error} />}
      {c
        ? <dl className={styles.counts} aria-label="What changed">
          <div><dt>Documents read</dt><dd>{c.documents}</dd></div>
          <div><dt>Values moved</dt><dd>{c.moved}</dd></div>
          <div><dt>Kept, not restated</dt><dd>{c.kept}</dd></div>
        </dl>
        : <p className={styles.empty}>Nothing has changed yet.</p>}
    </OverviewCard>
  );
}
