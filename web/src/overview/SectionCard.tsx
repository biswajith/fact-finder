// The summary cards: a section's rows as labelled fields, or Key dates as a timeline, in the Overview's one card.
import { Content, Dialog, DialogContainer, Heading } from '@adobe/react-spectrum';
import { Fragment, useState } from 'react';
import { Link } from 'react-router';
import type { Exhibit, RowChange, Section, SummaryRow } from '../api/blobs';
import { useValues } from '../api/valueQueries';
import { dayText } from '../lib/dates';
import { docLabels, labelOf, type ViewName } from '../lib/factsView';
import { ROWS_SHOWN, cardExhibits, datedRows, listItems, nextIndex, showFactsLink, sourcesOf, tableNumber, tablePage, todayIso } from '../lib/overviewView';
import { valueMark } from '../lib/valuesView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { Chip, StatusChip } from '../ui/Chip';
import { PictureCard, TableFigure } from '../ui/Exhibits';
import { CheckedText, LockHint, MoreButton, OverviewCard, footLink, hideAction } from './OverviewCard';
import styles from './SectionCard.module.css';

/** `locked`: the assistant keeps this card shown, so it cannot be hidden. */
interface Props { bid: string; s: Section; view: ViewName; onHide: () => void; locked?: boolean }

/** Where the row comes from, on its own line under the text; a long list is cut to two with the rest in a tooltip. */
function Sources({ r }: { r: SummaryRow }) {
  const src = sourcesOf(r.page);
  if (!src.shown) return null;
  return <span className={styles.src} title={src.all}>{src.shown.replaceAll('; ', ' · ')}{src.more > 0 && <> · +{src.more} more</>}</span>;
}

/** What a value the row cites says now, when a person should look: under review (to its conflict) or several values. */
function Mark({ bid, c }: { bid: string; c: RowChange }) {
  const values = useValues(bid, c.kind === 'value');
  const mark = c.kind === 'value' ? valueMark(bid, values.data, c.ref) : null;
  if (!mark) return null;
  return <Link to={mark.to} title={c.label} aria-label={`${mark.label}: ${c.label}`}><StatusChip status={mark.status} /></Link>;
}

/** The bid team's changes a row rests on, each a small link to its value on the Values page or its conflict on the Conflicts page. */
function Changes({ bid, r }: { bid: string; r: SummaryRow }) {
  if (!r.changes?.length) return null;
  return (
    <span className={styles.changes}>
      {r.changes.map((c) => (
        <Fragment key={`${c.kind}-${c.ref}`}>
          <Link to={`/bids/${bid}/${c.kind === 'value' ? 'values?q' : 'conflicts?id'}=${encodeURIComponent(c.ref)}`} title={c.label} aria-label={`Changed by the bid team: ${c.label}`}>
            <Chip tone="info">Changed by the bid team</Chip>
          </Link>
          <Mark bid={bid} c={c} />
        </Fragment>
      ))}
    </span>
  );
}

/** A row's text: a list when the summary joined three or more items, else the sentence. */
function Value({ text }: { text: string }) {
  const items = listItems(text);
  if (!items) return <>{text}</>;
  return <ul className={styles.list}>{items.map((x, i) => <li key={i}>{x}</li>)}</ul>;
}

function exhibitName(e: Exhibit, labels: Map<number, string>): string {
  const doc = labelOf(labels, e.doc_no);
  return e.kind === 'table' ? `${doc} p. ${tablePage(e.row)} table` : `${doc} p. ${e.page_label} picture`;
}

/** Each exhibit's name; two tables on one page are told apart by their number on it ("table 1", "table 7"). */
function exhibitNames(all: Exhibit[], labels: Map<number, string>): string[] {
  const names = all.map((e) => exhibitName(e, labels));
  return names.map((n, i) => {
    const e = all[i];
    return names.indexOf(n) !== names.lastIndexOf(n) && e.kind === 'table' ? `${n} ${tableNumber(e.row)}` : n;
  });
}

/** The tables and pictures the card's rows cite, each once, as links that open it whole. */
function Exhibits({ bid, rows }: { bid: string; rows: SummaryRow[] }) {
  const labels = docLabels(useCurrentBid().documents);
  const [open, setOpen] = useState<number | null>(null);
  const all = cardExhibits(rows);
  if (all.length === 0) return null;
  const names = exhibitNames(all, labels);
  const e = open === null ? null : all[open];
  return (
    <div className={styles.exhibits} aria-label="From the documents" role="group">
      <span className={styles.exLabel}>From the documents</span>
      {names.map((name, i) => <button key={name} type="button" className={styles.exhibit} onClick={() => setOpen(i)}>{name}</button>)}
      <DialogContainer onDismiss={() => setOpen(null)} isDismissable>
        {e && (
          <Dialog size="L">
            <Heading>{names[open!]}</Heading>
            <Content>
              {e.kind === 'table'
                ? <TableFigure bid={bid} docNo={e.doc_no} row={e.row} marked={[]} where={labelOf(labels, e.doc_no)} ids={false} startOpen />
                : <PictureCard bid={bid} docNo={e.doc_no} picture={e.picture} where={`${labelOf(labels, e.doc_no)}, page ${e.page_label}`} />}
            </Content>
          </Dialog>
        )}
      </DialogContainer>
    </div>
  );
}

/** The parts every summary card shares: its title and status, its menu, and the footer with its one link. */
function SummaryCard({ bid, s, view, onHide, locked = false, children }: Props & { children: React.ReactNode }) {
  const unchecked = s.rows.filter((r) => r.text && !r.checked).length;
  return (
    <OverviewCard
      title={s.title}
      status={<>{s.stale && <Chip tone="warn" title="A fact changed after this was written">Out of date</Chip>}{locked && <LockHint />}</>}
      actions={[hideAction(onHide, locked)]}
      meta={<>From {s.fact_count} facts · <CheckedText unchecked={unchecked} what="row" /></>}
      link={<Link className={footLink} to={showFactsLink(bid, s, view)}>Show the facts</Link>}>
      {s.rows.length === 0 ? <p className={styles.note}>Not written yet. Update summaries writes it from the facts.</p> : children}
    </OverviewCard>
  );
}

/** A summary as labelled fields: the first rows, then "Show N more rows"; the tables it cites once, under them. */
export function SectionCard(props: Props) {
  const { bid, s } = props;
  const [all, setAll] = useState(false);
  const rows = all ? s.rows : s.rows.slice(0, ROWS_SHOWN);
  return (
    <SummaryCard {...props}>
      <dl className={styles.rows}>
        {rows.map((r) => (
          <div key={`${r.row}-${r.text}`} className={styles.row}>
            <dt>{r.row}</dt>
            {r.text
              ? <dd><Value text={r.text} />{!r.checked && <> <Chip tone="warn" title="The figures in this row were not matched to its facts">Unchecked</Chip></>}<Sources r={r} /><Changes bid={bid} r={r} /></dd>
              : <dd className={styles.none}>Not stated</dd>}
          </div>
        ))}
      </dl>
      <MoreButton hidden={s.rows.length - ROWS_SHOWN} open={all} onToggle={() => setAll(!all)} />
      <Exhibits bid={bid} rows={s.rows} />
    </SummaryCard>
  );
}

/** Key dates as a timeline: days passed are muted and the next one is marked. Rows with no day ("TBD") are counted under it. */
export function DatesCard(props: Props) {
  const { bid, s } = props;
  const dated = datedRows(s.rows);
  const next = nextIndex(dated, todayIso());
  return (
    <SummaryCard {...props}>
      <ol className={styles.timeline}>
        {dated.map((r, i) => {
          const when = i === next ? 'next' : next === -1 || i < next ? 'past' : 'later';
          return (
            <li key={`${r.row}-${i}`} className={`${styles.stop} ${styles[when]}`} aria-current={when === 'next' ? 'date' : undefined}>
              <span className={styles.when}>{dayText(r.row)}{r.time && <span className={styles.time}> {r.time}</span>}</span>
              <span className={styles.pip} aria-hidden />
              <span>{when === 'next' ? <strong>{r.text}</strong> : r.text}{when === 'next' && <> <Chip tone="accent">Next</Chip></>}<Sources r={r} /><Changes bid={bid} r={r} /></span>
            </li>
          );
        })}
      </ol>
      {s.rows.length > dated.length && <p className={styles.note}>{s.rows.length - dated.length} more dates have no day yet (for example &ldquo;TBD&rdquo;). They are in the facts.</p>}
    </SummaryCard>
  );
}
