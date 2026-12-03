import { Item, Picker, SearchField } from '@adobe/react-spectrum';
import { useState } from 'react';
import { useSearchParams } from 'react-router';
import { useValues } from '../api/valueQueries';
import { docLabels } from '../lib/factsView';
import { SHOWS, filterValues, groupByThing, showOf } from '../lib/valuesView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { useParam } from '../ui/useParam';
import { ValueRow } from './ValueRow';
import styles from './ValuesPage.module.css';

/** One current value for each key, grouped by the thing it is about. Where documents disagree, the higher level wins until you decide. */
export function ValuesPage() {
  const bid = useCurrentBid();
  const [params] = useSearchParams();
  const [, setShow] = useParam('show');
  const [q, setQ] = useState(() => params.get('q') ?? '');  // a fact's panel links here filtered to its key
  const values = useValues(bid.bid_id);
  const show = showOf(params.get('show'));
  const all = values.data ?? [];
  const groups = groupByThing(filterValues(all, q, show));
  const labels = docLabels(bid.documents);
  return (
    <div className={page.page}>
      <PageHead title="Values" sub={`${all.length} values, one current value for each. Where documents disagree, the higher level wins until you decide.`} />
      <div className={styles.tools}>
        <SearchField aria-label="Search the values" value={q} onChange={setQ} width="size-3400" placeholder="Search the values" />
        <Picker aria-label="Show" selectedKey={show} width="size-3000" onSelectionChange={(k) => setShow(k === 'all' ? '' : String(k))}>
          {SHOWS.map((s) => <Item key={s.key}>{s.label}</Item>)}
        </Picker>
      </div>
      {values.isError && <InlineError title="The values could not be loaded" error={values.error} />}
      <div className={styles.table} role="table" aria-label="Values">
        <div className={`${styles.row} ${styles.headRow}`} role="row">
          <div role="columnheader">Value of</div><div role="columnheader">Current value</div><div role="columnheader">Where it comes from</div><div role="columnheader">Other stated values</div><div role="columnheader" />
        </div>
        {groups.map(([thing, rows]) => (
          <section key={thing} aria-label={thing}>
            <h2 className={styles.group}>{thing} <span className={styles.dim}>{rows.length}</span></h2>
            {rows.map((v) => <ValueRow key={v.key} v={v} bid={bid.bid_id} labels={labels} />)}
          </section>
        ))}
        {values.data && groups.length === 0 && <div className={page.empty}>No value matches.</div>}
      </div>
    </div>
  );
}
