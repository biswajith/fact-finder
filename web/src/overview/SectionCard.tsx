import { Disclosure, DisclosurePanel, DisclosureTitle } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import type { Section, SummaryRow } from '../api/blobs';
import { pagesOf, type ViewName } from '../lib/factsView';
import { OPEN_BY_DEFAULT, datedRows, dayWords, showFactsLink } from '../lib/overviewView';
import { Chip } from '../ui/Chip';
import page from '../ui/Page.module.css';
import styles from './SectionCard.module.css';

interface Props { bid: string; s: Section; view: ViewName }

function Pages({ r }: { r: SummaryRow }) {
  return <>{pagesOf(r.page) && <span className={styles.page}> p. {pagesOf(r.page)}</span>}</>;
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
      <Disclosure defaultExpanded={OPEN_BY_DEFAULT.includes(s.key)}>
        <DisclosureTitle><Head s={s} /></DisclosureTitle>
        <DisclosurePanel>
          <dl className={styles.rows}>
            {s.rows.map((r) => (
              <div key={`${r.row}-${r.text}`} className={styles.rowItem}>
                <dt>{r.row}</dt>
                <dd>{r.text}<Pages r={r} />{!r.checked && <> <Chip tone="warn" title="The figures in this row were not matched to its facts">Unchecked</Chip></>}</dd>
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
      <Disclosure defaultExpanded={OPEN_BY_DEFAULT.includes(s.key)}>
        <DisclosureTitle><Head s={s} /></DisclosureTitle>
        <DisclosurePanel>
          <ol className={styles.timeline}>
            {dated.map((r, i) => (
              <li key={`${r.row}-${i}`} className={styles.stop}>
                <span className={styles.when}>{dayWords(r.row)}{r.time && <span className={styles.time}> {r.time}</span>}</span>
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
