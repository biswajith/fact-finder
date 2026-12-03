import { Disclosure, DisclosurePanel, DisclosureTitle } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import type { Exhibit, Section, SummaryRow } from '../api/blobs';
import { docLabels, labelOf, type ViewName } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { PictureCard, TableFigure } from '../ui/Exhibits';
import { dayText } from '../lib/dates';
import { OPEN_BY_DEFAULT, datedRows, showFactsLink, sourcesOf } from '../lib/overviewView';
import { Chip } from '../ui/Chip';
import page from '../ui/Page.module.css';
import styles from './SectionCard.module.css';

interface Props { bid: string; s: Section; view: ViewName }

/** Where the row comes from, on its own line under the text; a long list is cut to two with the rest in a tooltip. */
function Pages({ r }: { r: SummaryRow }) {
  const src = sourcesOf(r.page);
  if (!src.shown) return null;
  return <span className={styles.page} title={src.all}>{src.shown}{src.more > 0 && <> +{src.more} more</>}</span>;
}

/** The pictures a row's facts were read from, then the tables it cites rows of: the first open, the others folded. */
function Exhibits({ bid, exhibits }: { bid: string; exhibits: Exhibit[] }) {
  const labels = docLabels(useCurrentBid().documents);
  if (exhibits.length === 0) return null;
  let tables = 0;
  return (
    <div className={styles.exhibits}>
      {exhibits.map((e) => e.kind === 'picture'
        ? <PictureCard key={`p${e.doc_no}:${e.picture}`} bid={bid} docNo={e.doc_no} picture={e.picture} where={`${labelOf(labels, e.doc_no)}, page ${e.page_label}`} />
        : <TableFigure key={`t${e.doc_no}:${e.row}`} bid={bid} docNo={e.doc_no} row={e.row} marked={[]} where={labelOf(labels, e.doc_no)} ids={false} startOpen={tables++ === 0} />)}
    </div>
  );
}

/** A summary that has not been written yet says so, instead of drawing an empty box. */
function NotWritten() {
  return <p className={styles.note}>Not written yet. Update summaries writes it from the facts.</p>;
}

function Head({ s }: { s: Section }) {
  return (
    <span className={styles.head}>
      <span className={styles.h}>{s.title}</span>
      {s.stale && <Chip tone="warn" title="A fact changed after this was written">Out of date</Chip>}
    </span>
  );
}

function Foot({ bid, s, view }: Props) {
  return <footer className={styles.foot}><Link className={styles.show} to={showFactsLink(bid, s, view)}>Show the facts ({s.fact_count})</Link></footer>;
}

/** A summary card: its rows are fixed, and one link goes to the facts it was written from. Folded unless it is one of the three that matter first. */
export function SectionCard({ bid, s, view }: Props) {
  return (
    <section className={`${page.card} ${styles.card}`} aria-label={s.title}>
      <Disclosure isQuiet defaultExpanded={OPEN_BY_DEFAULT.includes(s.key)}>
        <DisclosureTitle><Head s={s} /></DisclosureTitle>
        <DisclosurePanel>
          {s.rows.length === 0 && <NotWritten />}
          <dl className={styles.rows}>
            {s.rows.map((r) => (
              <div key={`${r.row}-${r.text}`} className={styles.rowItem}>
                <dt>{r.row}</dt>
                {r.text
                  ? <dd>{r.text}{!r.checked && <> <Chip tone="warn" title="The figures in this row were not matched to its facts">Unchecked</Chip></>}<Pages r={r} /><Exhibits bid={bid} exhibits={r.exhibits ?? []} /></dd>
                  : <dd className={styles.none}>Not stated in the documents</dd>}
              </div>
            ))}
          </dl>
          <Foot bid={bid} s={s} view={view} />
        </DisclosurePanel>
      </Disclosure>
    </section>
  );
}

/** Key dates as a timeline. Rows with no day ("TBD") are counted under it, not drawn. */
export function DatesCard({ bid, s, view }: Props) {
  const dated = datedRows(s.rows);
  return (
    <section className={`${page.card} ${styles.card}`} aria-label={s.title}>
      <Disclosure isQuiet defaultExpanded={OPEN_BY_DEFAULT.includes(s.key)}>
        <DisclosureTitle><Head s={s} /></DisclosureTitle>
        <DisclosurePanel>
          {s.rows.length === 0 && <NotWritten />}
          <ol className={styles.timeline}>
            {dated.map((r, i) => (
              <li key={`${r.row}-${i}`} className={styles.stop}>
                <span className={styles.when}>{dayText(r.row)}{r.time && <span className={styles.time}> {r.time}</span>}</span>
                <span className={styles.pip} aria-hidden />
                <span>{r.text}<Pages r={r} /></span>
              </li>
            ))}
          </ol>
          {s.rows.length > dated.length && <p className={styles.note}>{s.rows.length - dated.length} more dates have no day yet (for example &ldquo;TBD&rdquo;). They are in the facts.</p>}
          <Foot bid={bid} s={s} view={view} />
        </DisclosurePanel>
      </Disclosure>
    </section>
  );
}
