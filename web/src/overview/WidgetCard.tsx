// A widget on the Overview (docs/overview-widgets-proposal.md): a summary or a table written from a prompt, or a chart pinned from the
// chat. It shows what was written and checked, says when it is being written or out of date, and how it is made: what it
// asks for and the facts it uses, never the categories behind them.
import { ActionMenu, Button, Item, ProgressCircle } from '@adobe/react-spectrum';
import { useEffect, useRef, useState } from 'react';
import type { Widget } from '../api/types';
import { useRemoveWidget, useToLibrary, useWriteWidget } from '../api/widgetQueries';
import { ChartBlock } from '../chat/ChartBlock';
import { WriteupBlock } from '../chat/WriteupBlock';
import { ORIGIN_LABEL, REFRESH_LABEL, formText, usesText, wantsWriting } from '../lib/widgetsView';
import { Chip } from '../ui/Chip';
import { InlineError } from '../ui/InlineError';
import page from '../ui/Page.module.css';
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

function Status({ w }: { w: Widget }) {
  if (w.writing) return <span className={styles.writing} role="status"><ProgressCircle size="S" isIndeterminate aria-label={`Writing ${w.title}`} />Writing</span>;
  if (w.stale) return <Chip tone="warn" title="Its facts or what it asks for changed after it was written">Out of date</Chip>;
  return null;
}

function Body({ bid, w }: { bid: string; w: Widget }) {
  if (w.chart_id) return <ChartBlock bid={bid} chartId={w.chart_id} />;
  if (w.table_id) return <TableBlock bid={bid} tableId={w.table_id} />;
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

interface Props { bid: string; w: Widget; onEdit: (w: Widget) => void }

/** What the card's menu offers: a chart pinned from the chat is only ever removed. */
function menuItems(w: Widget) {
  const written = w.shape !== 'chart';
  return [
    ...(written ? [<Item key="write">Write again</Item>, <Item key="edit">Edit…</Item>] : []),
    ...(written && w.origin === 'bid' ? [<Item key="library">Save to library</Item>] : []),
    <Item key="remove">Remove from this bid</Item>,
  ];
}

function ErrorBar({ w, onRetry }: { w: Widget; onRetry: () => void }) {
  return (
    <div className={styles.error} role="alert">
      <span>It could not be written: {w.error}</span>
      {w.shape !== 'chart' && <Button variant="secondary" style="outline" onPress={onRetry}>Try again</Button>}
    </div>
  );
}

export function WidgetCard({ bid, w, onEdit }: Props) {
  const write = useWriteWhenShown(bid, w);
  const toLibrary = useToLibrary(bid);
  const remove = useRemoveWidget(bid);
  const [how, setHow] = useState(false);
  const failed = write.error ?? toLibrary.error ?? remove.error;
  const actions: Record<string, () => void> = {
    write: () => write.mutate(w.id), edit: () => onEdit(w), library: () => toLibrary.mutate(w.id), remove: () => remove.mutate(w.id),
  };
  return (
    <section className={`${page.card} ${styles.card}`} aria-label={w.title}>
      <header className={styles.head}>
        <h2 className={styles.h}>{w.title}</h2>
        <Chip tone={w.origin === 'library' ? 'info' : 'accent'} title={w.made}>{ORIGIN_LABEL[w.origin]}</Chip>
        <Status w={w} />
        <span className={styles.spacer} />
        <ActionMenu isQuiet aria-label={`Actions for ${w.title}`} onAction={(k) => actions[String(k)]?.()} align="end">{menuItems(w)}</ActionMenu>
      </header>
      {w.error && <ErrorBar w={w} onRetry={() => write.mutate(w.id)} />}
      {failed && <InlineError title="That did not work" error={failed} />}
      <div className={w.writing ? styles.dim : undefined}><Body bid={bid} w={w} /></div>
      <footer className={styles.foot}>
        <span>{usesText(w.fact_count, w.sources)}</span>
        <button type="button" className={styles.link} aria-expanded={how} onClick={() => setHow(!how)}>How this is made</button>
      </footer>
      {how && <How w={w} />}
    </section>
  );
}
