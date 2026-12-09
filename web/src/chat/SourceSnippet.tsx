import { Fragment } from 'react';
import type { Fact } from '../api/types';
import { Link } from 'react-router';
import { useFact } from '../api/factQueries';
import { useConflicts } from '../api/conflictQueries';
import { useFactHref } from '../facts/useFactHref';
import { isReplaced, labelOf, pageText } from '../lib/factsView';
import { isOpen } from '../lib/conflictsView';
import { internalOnly, staleOf } from '../lib/factExtras';
import { Chip } from '../ui/Chip';
import { useCurrentBid } from '../shell/useCurrentBid';
import { docLabels } from '../lib/factsView';
import { picturesOf, tablesOf } from '../lib/exhibitsView';
import { PictureCard, TableFigure } from '../ui/Exhibits';
import styles from './Markdown.module.css';

/** Why the quoted wording may not be the last word: replaced by a later document, or out of date. */
const warningOf = (f: Fact): string => (isReplaced(f) ? 'This fact was replaced by a later document.' : staleOf(f) && `Check: ${staleOf(f)}`);

function Quotes({ f }: { f: Fact }) {
  const quoted = f.citations.filter((c) => c.text.trim());
  if (quoted.length === 0) return <>{f.text}</>;
  return <>{quoted.map((c, i) => <Fragment key={`${c.doc_no}${c.id}${i}`}>{i > 0 && ' '}{c.speaker ? <span>{String(c.speaker)}: </span> : null}<mark>{c.text}</mark></Fragment>)}</>;
}

/** The wording a fact rests on, from its stored citations (never typed by the model), with a link to open the fact. */
export function SourceSnippet({ bid, factId }: { bid: string; factId: string }) {
  const f = useFact(bid, factId).data;
  const conflicts = useConflicts(bid).data;
  const labels = docLabels(useCurrentBid().documents);
  const hrefFor = useFactHref(bid);
  if (!f || f.deleted) return null;
  const first = f.citations[0];
  const where = first ? [labelOf(labels, first.doc_no), pageText(first)].filter(Boolean).join(', ') : 'Source';
  const internal = internalOnly(f.citations);
  const open = conflicts?.some((c) => isOpen(c) && c.fact_ids.includes(factId));
  return (
    <figure className={styles.source}>
      <figcaption className={styles.sourceHead}>
        <span>{where}{internal && <> <Chip tone="internal">Internal</Chip></>}</span>
        <Link to={hrefFor(factId)} aria-label={`Open fact ${factId}`}>Open the fact</Link>
      </figcaption>
      <div className={styles.sourceBody}><Quotes f={f} /></div>
      {picturesOf(f.citations).map((p) => <PictureCard key={`${p.docNo}:${p.picture}`} bid={bid} docNo={p.docNo} picture={p.picture} where={where} />)}
      {tablesOf(f.citations).map((t) => <TableFigure key={`${t.docNo}:${t.row}`} bid={bid} docNo={t.docNo} row={t.row} marked={t.rows} where={labelOf(labels, t.docNo)} ids={false} startOpen={false} />)}
      {open ? <div className={styles.warn}>Open conflict on this fact. <Link to={`/bids/${bid}/conflicts`}>See conflicts</Link></div> : <div className={styles.warn}>{warningOf(f)}</div>}
    </figure>
  );
}
