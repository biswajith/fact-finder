import { useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { useCategoryNames } from '../api/queries';
import { useCurrentBid } from '../shell/useCurrentBid';
import type { Change } from '../api/types';
import { type ChangeDetails, DOC_FACTS_SHOWN, type DocChange, correctionWords, detailsOf, docCounts, docOf, fieldName, fieldValue, wordDiff } from '../lib/changesView';
import { factsLink } from '../lib/factsView';
import { Chip } from '../ui/Chip';
import styles from './ChangesPage.module.css';

function Field({ field, before, after }: { field: string; before: unknown; after: unknown }) {
  const names = useCategoryNames();
  const text = typeof after === 'string' && typeof before === 'string';
  return (
    <p className={styles.diff}>
      <span className={styles.field}>{fieldName(field)}</span>
      {text
        ? wordDiff(before, after).map((p, i) => <span key={i} className={styles[p.kind]}>{p.text}</span>)
        : <OldNew before={fieldValue(field, before, names)} after={fieldValue(field, after, names)} />}
    </p>
  );
}

/** A value before and after a change: the old one struck out, the new one marked. */
function OldNew({ before, after }: { before: string; after: string }) {
  return <>{before && <><del className={styles.del}>{before}</del>{'\u2192 '}</>}<ins className={styles.ins}>{after}</ins></>;
}

/** A set value: its name, the value it replaced and the new one. */
function SetValue({ c, d }: { c: Change; d: ChangeDetails }) {
  const before = typeof d.before.value === 'string' ? d.before.value : '';
  return (
    <p className={styles.diff}>
      <span className={styles.field}>{d.valueName}</span>
      <OldNew before={before} after={typeof c.fields.value === 'string' ? c.fields.value : ''} />
    </p>
  );
}

/** An added fact: its words, its category and the page it cites. */
function Added({ c, page }: { c: Change; page: string }) {
  const names = useCategoryNames();
  const category = c.fields.category;
  return (
    <>
      <p className={styles.diff}>{typeof c.fields.text === 'string' ? c.fields.text : c.fact_text}</p>
      <div className={styles.tags}>
        {typeof category === 'string' && <Chip>{fieldValue('category', category, names)}</Chip>}
        {page && <Chip>Page {page}</Chip>}
      </div>
    </>
  );
}

/** A choice on a conflict: the conflict, what was chosen, and what that changed. */
function Choice({ d }: { d: ChangeDetails }) {
  return (
    <>
      <p className={styles.diff}>{d.conflictTitle}{d.choice && <><br /><strong>Chosen: {d.choice}</strong></>}</p>
      {d.effects.length > 0 && (
        <section className={styles.effects} aria-label="What it changed">
          <h3 className={styles.effectsHead}>What it changed</h3>
          <ul>{d.effects.map((x, i) => <li key={i}>{x}</li>)}</ul>
        </section>
      )}
    </>
  );
}

function DocValues({ bid, d }: { bid: string; d: DocChange }) {
  return (
    <>
      {d.values.map((v) => (
        <p key={v.key} className={styles.diff}>
          <span className={styles.field}>{v.name}</span>
          <OldNew before={v.before} after={v.after} />
          {' '}
          <Link to={factsLink(bid, { fact: v.fact_id })} className={styles.link}>Open the fact</Link>
        </p>
      ))}
      {d.kept.length > 0 && (
        <section className={styles.effects} aria-label="Kept, not restated">
          <h3 className={styles.effectsHead}>Kept, not restated</h3>
          <ul>
            {d.kept.map((k) => (
              <li key={k.fact_id}>
                <span className={styles.field}>{k.name}</span>{k.value} {'\u2014'} kept. <span className={styles.reason}>{d.label} replaced its section but didn't restate it.</span>
                {' '}
                <Link to={factsLink(bid, { fact: k.fact_id })} className={styles.link}>Open the fact</Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  );
}

/** The facts the document replaced (old words to new) and removed (struck out), five of them until "Show all". */
function DocFacts({ d }: { d: DocChange }) {
  const [all, setAll] = useState(false);
  const rows = [
    ...d.replaced.map((r) => ({ id: r.fact_id, text: r.text, by: r.by_text })),
    ...d.removed.map((r) => ({ id: r.fact_id, text: r.text, by: null as string | null })),
  ];
  if (rows.length === 0) return null;
  const shown = all ? rows : rows.slice(0, DOC_FACTS_SHOWN);
  return (
    <>
      {shown.map((r) => r.by === null
        ? <p key={r.id} className={`${styles.diff} ${styles.removed}`}>{r.text}</p>
        : <p key={r.id} className={styles.diff}>{wordDiff(r.text, r.by).map((p, i) => <span key={i} className={styles[p.kind]}>{p.text}</span>)}</p>)}
      {rows.length > DOC_FACTS_SHOWN && (
        <button type="button" className={styles.more} aria-expanded={all} onClick={() => setAll(!all)}>{all ? 'Show fewer' : `Show all ${rows.length}`}</button>
      )}
    </>
  );
}

/** The team corrections the document was weighed against (DECISIONS 7.5), each a link to its conflict with where it stands. */
function DocCorrections({ bid, d }: { bid: string; d: DocChange }) {
  if (d.corrections.length === 0) return null;
  return (
    <section className={styles.effects} aria-label="Your changes it met">
      <h3 className={styles.effectsHead}>Your changes it met</h3>
      <ul>
        {d.corrections.map((x) => (
          <li key={x.conflict_id}>
            <Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(x.conflict_id)}`}>{x.title}</Link>
            {' '}<Chip tone={x.status === 'asked' ? 'warn' : 'neutral'}>{correctionWords(x.status)}</Chip>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** What a document did: the values it moved, the keyed facts it kept without restating, the facts it replaced or removed, a line of counts, the conflicts it raised with who said what, and the team corrections it met. */
function Document({ c }: { c: Change }) {
  const bid = useCurrentBid().bid_id;
  const d = docOf(c.fields);
  const counts = docCounts(d);
  return (
    <>
      <DocValues bid={bid} d={d} />
      <DocFacts d={d} />
      {counts && <p className={styles.reason}>{counts}</p>}
      {d.raised.length > 0 && (
        <section className={styles.effects} aria-label="Conflicts it raised">
          <h3 className={styles.effectsHead}>Conflicts it raised</h3>
          <ul>
            {d.raised.map((x) => (
              <li key={x.id}>
                <Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(x.id)}`}>{x.title}</Link>
                {x.said.map((s) => <div key={s} className={styles.reason}>{s}</div>)}
              </li>
            ))}
          </ul>
        </section>
      )}
      <p className={styles.reason}>To undo one of these, reject the link on the fact.</p>
      <DocCorrections bid={bid} d={d} />
    </>
  );
}

/** A change of the Overview's layout: the server's words (which card, hidden, shown, moved or added) and a link to the page, which
 *  opens the card the change is about (a card hidden is not there to open). */
function OverviewChange({ c, d }: { c: Change; d: ChangeDetails }) {
  const bid = useCurrentBid().bid_id;
  const card = c.fields.what === 'hide' || ['hidden', 'arranged'].includes(String(c.fields.how)) ? '' : String(c.fields.card ?? '');
  return (
    <p className={styles.diff}>
      {d.description}{d.description && ' '}
      <Link to={`/bids/${bid}/overview${card ? `?card=${encodeURIComponent(card)}` : ''}`} className={styles.link}>Open the Overview</Link>
    </p>
  );
}

type Body = (c: Change, d: ChangeDetails) => ReactNode;

/** What each kind of change shows; any other shows its description, when it has one. */
const BODIES: Record<string, Body> = {
  document: (c) => <Document c={c} />,
  overview: (c, d) => <OverviewChange c={c} d={d} />,
  edit: (c, d) => <>{Object.entries(c.fields).map(([k, after]) => <Field key={k} field={k} before={d.before[k]} after={after} />)}</>,
  add: (c, d) => <Added c={c} page={d.page} />,
  delete: (c) => <p className={`${styles.diff} ${styles.removed}`}>{c.fact_text}</p>,
  raise: (_, d) => <p className={styles.diff}>{d.conflictTitle}</p>,
  resolve: (_, d) => <Choice d={d} />,
  set_value: (c, d) => (d.valueName ? <SetValue c={c} d={d} /> : <p className={styles.diff}>{d.description}</p>),
};

/** What one change did, as a marked-up text, a sentence, or the words of the conflict and the choice. */
export function ChangeBody({ c }: { c: Change }) {
  const d = detailsOf(c);
  const body = BODIES[c.op];
  if (body) return body(c, d);
  return d.description ? <p className={styles.diff}>{d.description}</p> : null;
}
