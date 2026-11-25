import { Item, Picker } from '@adobe/react-spectrum';
import { conflicts, overviews, sections, type Section } from '../durham';
import { VIEWS, pagesOf, type ViewName } from '../factsView';
import { Chip } from '../ui/Chip';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { Link, href, useRoute, withQuery } from '../router';
import styles from './OverviewPage.module.css';

const FACTS = '/bids/durham/facts';
const ORDER = ['submission', 'gates', 'buyer', 'scoring', 'contract', 'requirements', 'questions'];

function ShowFacts({ s, view }: { s: Section; view: ViewName }) {
  return <Link className={styles.show} to={href(FACTS, { cats: s.codes.join(','), view: view === 'All' ? undefined : view })}>Show the facts ({s.fact_count})</Link>;
}

function Card({ s, view }: { s: Section; view: ViewName }) {
  return (
    <section className={`${page.card} ${styles.card}`} aria-labelledby={`h-${s.key}`}>
      <header className={styles.cardHead}>
        <h2 id={`h-${s.key}`} className={styles.h}>{s.title}</h2>
        {s.stale && <Chip tone="warn" title="A fact changed after this was written">Out of date</Chip>}
      </header>
      <dl className={styles.rows}>
        {s.rows.map((r) => (
          <div key={r.row} className={styles.rowItem}>
            <dt>{r.row}</dt>
            <dd>{r.text}{pagesOf(r.page) && <span className={styles.page}> p. {pagesOf(r.page)}</span>}</dd>
          </div>
        ))}
      </dl>
      <footer className={styles.foot}><ShowFacts s={s} view={view} /></footer>
    </section>
  );
}

export function OverviewPage() {
  const { query, go } = useRoute();
  const view = (VIEWS as readonly string[]).includes(query.get('view') ?? '') ? (query.get('view') as ViewName) : 'All';
  const o = overviews[view];
  const byKey = new Map(sections.map((s) => [s.key, s]));
  const dates = byKey.get('dates');
  const dated = (dates?.rows ?? []).filter((r) => r.row);
  const openConflicts = conflicts.filter((c) => c.status === 'open').length;
  const tiles: { label: string; n: number; to: string }[] = [
    { label: 'Open conflicts', n: openConflicts, to: '/bids/durham/conflicts' },
    { label: 'Risks', n: o.counts.risk, to: href(FACTS, { flag: 'risk', view: view === 'All' ? undefined : view }) },
    { label: 'Mandatory', n: o.counts.mandatory, to: href(FACTS, { flag: 'mandatory', view: view === 'All' ? undefined : view }) },
    { label: 'Unclear', n: o.counts.unclear, to: href(FACTS, { flag: 'unclear', view: view === 'All' ? undefined : view }) },
  ];
  return (
    <div className={page.page}>
      <PageHead title="Overview" sub="What the documents say, in the order a bid manager needs it.">
        <Picker aria-label="Which facts" selectedKey={view} onSelectionChange={(k) => go(href(`/bids/durham/overview`, withQuery(query, { view: k === 'All' ? undefined : String(k) })), { replace: true })} width="size-2000">
          {VIEWS.map((v) => <Item key={v}>{v === 'All' ? 'All facts' : v === 'Bid' ? 'Bid facts' : 'After award'}</Item>)}
        </Picker>
      </PageHead>
      <div className={styles.tiles}>
        {tiles.map((t) => (
          <Link key={t.label} to={t.to} className={styles.tile}><span className={styles.n}>{t.n}</span><span className={styles.tl}>{t.label}</span></Link>
        ))}
      </div>

      {dates && (
        <section className={`${page.card} ${styles.dates}`} aria-labelledby="h-dates">
          <header className={styles.cardHead}>
            <h2 id="h-dates" className={styles.h}>Key dates</h2>
            {dates.stale && <Chip tone="warn" title="A fact changed after this was written">Out of date</Chip>}
            <span className={styles.spacer} />
            <ShowFacts s={dates} view={view} />
          </header>
          <ol className={styles.timeline}>
            {dated.map((r, i) => (
              <li key={`${r.row}-${i}`} className={styles.stop}>
                <span className={styles.when}>{new Date(r.row).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })}{r.time && <span className={styles.time}> {r.time}</span>}</span>
                <span className={styles.pip} aria-hidden />
                <span className={styles.what}>{r.text}{pagesOf(r.page) && <span className={styles.page}> p. {pagesOf(r.page)}</span>}</span>
              </li>
            ))}
          </ol>
          {dates.rows.length > dated.length && <p className={styles.note}>{dates.rows.length - dated.length} more dates have no day yet (for example &ldquo;TBD&rdquo;). They are in the facts.</p>}
        </section>
      )}

      <div className={styles.grid}>
        {ORDER.map((k) => byKey.get(k)).filter((s): s is Section => !!s).map((s) => <Card key={s.key} s={s} view={view} />)}
      </div>
    </div>
  );
}
