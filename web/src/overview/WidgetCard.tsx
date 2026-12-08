// A widget on the Overview (docs/overview-widgets-proposal.md): a summary or a table written from a prompt, or a chart pinned from the
// chat. It shows what was written and checked, says when it is being written or out of date, and how it is made: what it
// asks for and the facts it uses, never the categories behind them.
import { Button, ProgressCircle } from '@adobe/react-spectrum';
import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { useTable, useWriteup } from '../api/chatQueries';
import type { Widget } from '../api/types';
import { useRemoveWidget, useToLibrary, useWriteWidget } from '../api/widgetQueries';
import { ChartBlock } from '../chat/ChartBlock';
import { WriteupBlock, writeupText } from '../chat/WriteupBlock';
import { REFRESH_LABEL, formText, tableCsv, usesText, wantsWriting } from '../lib/widgetsView';
import { Chip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import { AddedBadge, CheckedText, LockHint, OverviewCard, footLink, hideAction, type MenuAction } from './OverviewCard';
import { TableBlock } from './TableBlock';
import styles from './WidgetCard.module.css';

/** Writes the widget once when it is shown and wants writing; never again for the same version while this page is open. */
function useWriteWhenShown(bid: string, w: Widget) {
  const write = useWriteWidget(bid);
  const asked = useRef('');
  useEffect(() => {
    const at = `${w.id}:${w.version}:${w.writeup_id}`;
    if (wantsWriting(w) && asked.current !== at) {
      asked.current = at;
      write.mutate(w.id);
    }
  }, [w, write]);
  return write;
}

/** What the header says: that the assistant added it, that it is always shown, and that it is being written or out of date. */
function Status({ w, byAssistant, locked }: { w: Widget; byAssistant: boolean; locked: boolean }) {
  return <>{byAssistant && <AddedBadge />}{locked && <LockHint />}<Progress w={w} /></>;
}

function Progress({ w }: { w: Widget }) {
  if (w.writing) return <span className={styles.writing} role="status"><ProgressCircle size="S" isIndeterminate aria-label={`Writing ${w.title}`} />Writing</span>;
  if (w.stale) return <Chip tone="warn" title="Its facts or what it asks for changed after it was written">Out of date</Chip>;
  return null;
}

function Body({ bid, w }: { bid: string; w: Widget }) {
  if (w.chart_id) return <ChartBlock bid={bid} chartId={w.chart_id} />;
  if (w.table_id) return <TableBlock bid={bid} tableId={w.table_id} inCard />;
  if (w.writeup_id) return <WriteupBlock bid={bid} writeupId={w.writeup_id} inCard />;
  return <p className={styles.empty}>{w.writing ? 'It is being written from its facts.' : 'Not written yet.'}</p>;
}

function How({ w }: { w: Widget }) {
  return (
    <dl className={styles.how} aria-label="How this is made">
      <div><dt>Shows</dt><dd>{w.about}</dd></div>
      <div><dt>Uses</dt><dd>{usesText(w.fact_count, w.sources)}</dd></div>
      <div><dt>Drawn as</dt><dd>{formText(w.shape, w.columns)}</dd></div>
      <div><dt>Written</dt><dd>{w.shape === 'chart' ? 'Drawn by the chat; ask it again to redraw' : REFRESH_LABEL[w.refresh]}</dd></div>
      <div><dt>From</dt><dd>{w.made}{w.version > 1 ? ` · version ${w.version}` : ''}</dd></div>
    </dl>
  );
}

/** What was written and checked: the stored write-up or table, read once (the body reads the same). */
function useWritten(bid: string, w: Widget) {
  const writeup = useWriteup(bid, w.writeup_id, !!w.writeup_id && !w.table_id && !w.chart_id).data;
  const table = useTable(bid, w.table_id, !!w.table_id).data;
  const unchecked = writeup ? writeup.sections.filter((s) => !s.checked).length : table ? table.checks.dropped : 0;
  const copy = writeup ? () => writeupText(writeup) : table ? () => tableCsv(table.columns, table.rows.map((r) => r.cells)) : null;
  return { known: !!(writeup ?? table), unchecked, copy, isTable: !!table };
}

/** `byAssistant`: the assistant made or picked it for this bid; `locked`: it keeps it shown, so it cannot be hidden. */
interface Props { bid: string; w: Widget; onEdit: (w: Widget) => void; onHide: () => void; byAssistant: boolean; locked: boolean }

function ErrorBar({ w, onRetry }: { w: Widget; onRetry: () => void }) {
  return (
    <div className={styles.error} role="alert">
      <span>It could not be written: {w.error}</span>
      {w.shape !== 'chart' && <Button variant="secondary" style="outline" onPress={onRetry}>Try again</Button>}
    </div>
  );
}

type Written = ReturnType<typeof useWritten>;

/** What the card's menu offers. A chart pinned from the chat is not written here: it is only hidden or removed. */
function menu(w: Widget, written: Written, how: boolean, locked: boolean, run: { write: () => void; edit: () => void; library: () => void; how: () => void; hide: () => void; remove: () => void }): MenuAction[] {
  const byWriting = w.shape !== 'chart';
  const copy = written.copy;
  return [
    ...(byWriting ? [{ key: 'write', label: 'Write again', run: run.write }, { key: 'edit', label: 'Edit…', run: run.edit }] : []),
    ...(byWriting && w.origin === 'bid' ? [{ key: 'library', label: 'Save to library', run: run.library }] : []),
    { key: 'how', label: how ? 'Hide how this is made' : 'How this is made', run: run.how },
    ...(copy ? [{ key: 'copy', label: written.isTable ? 'Copy as CSV' : 'Copy', run: () => void navigator.clipboard.writeText(copy()) }] : []),
    hideAction(run.hide, locked),
    { key: 'remove', label: 'Remove from this bid', run: run.remove },
  ];
}

/** The footer's left: what kind of widget, the facts it uses, and what was checked. */
function Meta({ w, written }: { w: Widget; written: Written }) {
  return (
    <>
      <Chip tone="neutral" title={w.made}>{w.origin === 'library' ? 'Library widget' : 'Widget'}</Chip>
      <span title={usesText(w.fact_count, w.sources)}>From {w.fact_count} {w.fact_count === 1 ? 'fact' : 'facts'}</span>
      {written.known && <> · <CheckedText unchecked={written.unchecked} what={written.isTable ? 'row' : 'section'} /></>}
    </>
  );
}

/** A widget in the Overview's one card. Its menu holds what the reader does with it: write it again, edit it, keep it in
 * the library, see how it is made, copy it, hide it, or take it off the bid. */
export function WidgetCard({ bid, w, onEdit, onHide, byAssistant, locked }: Props) {
  const write = useWriteWhenShown(bid, w);
  const toLibrary = useToLibrary(bid);
  const remove = useRemoveWidget(bid);
  const written = useWritten(bid, w);
  const [how, setHow] = useState(false);
  const failed = write.error ?? toLibrary.error ?? remove.error;
  const actions = menu(w, written, how, locked, {
    write: () => write.mutate(w.id), edit: () => onEdit(w), library: () => toLibrary.mutate(w.id), how: () => setHow(!how),
    hide: onHide, remove: () => remove.mutate(w.id),
  });
  const page = w.writeup_id && !w.table_id && !w.chart_id;
  return (
    <OverviewCard title={w.title} status={<Status w={w} byAssistant={byAssistant} locked={locked} />} actions={actions} meta={<Meta w={w} written={written} />}
      link={page ? <Link className={footLink} to={`/bids/${bid}/summaries/${w.writeup_id}`}>Open as a page</Link> : undefined}>
      {w.error && <ErrorBar w={w} onRetry={() => write.mutate(w.id)} />}
      {failed && <InlineError title="That did not work" error={failed} />}
      <div className={w.writing ? styles.dim : undefined}><Body bid={bid} w={w} /></div>
      {how && <How w={w} />}
    </OverviewCard>
  );
}
