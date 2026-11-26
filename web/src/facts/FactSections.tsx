import { Button } from '@adobe/react-spectrum';
import { Link } from 'react-router';
import { useFact, useRejectRelation } from '../api/factQueries';
import type { Fact } from '../api/types';
import { agreementOf, conflictIdsOf, kindWords, otherEnd, playbookOf, relationsOf, votesOf, type Relation } from '../lib/factExtras';
import { labelOf } from '../lib/factsView';
import { Chip } from '../ui/Chip';
import { CitationLine } from '../ui/CitationLine';
import { InlineError } from '../ui/InlineError';
import styles from './FactDetail.module.css';
import { PageImage, pageChoices } from './PageImage';

interface Ctx { bid: string; fact: Fact; labels: Map<number, string>; pdfs: Set<number>; hrefFor: (id: string) => string }

/** The quoted words the fact rests on, the document it was read from, and the cited page when the document has one. */
export function Sources({ bid, fact, labels, pdfs }: Omit<Ctx, 'hrefFor'>) {
  const playbook = playbookOf(fact);
  const choices = pageChoices(fact.citations, pdfs, labels);
  return (
    <>
      <h3 className={styles.h}>Where it comes from</h3>
      {fact.citations.length ? fact.citations.map((c) => <CitationLine key={`${c.doc_no}:${c.id}`} c={c} label={labelOf(labels, c.doc_no)} />) : <p className={styles.muted}>No citation.</p>}
      <p className={styles.muted}>Read from {labelOf(labels, fact.doc_no)}{playbook && ` (${playbook})`}.</p>
      {choices.length > 0 && <PageImage key={`${fact.fact_id}:${choices[0].key}`} bid={bid} factId={fact.fact_id} choices={choices} />}
    </>
  );
}

export function Reading({ fact }: { fact: Fact }) {
  const agreement = agreementOf(fact);
  const votes = votesOf(fact);
  return (
    <>
      <h3 className={styles.h}>How sure the reading is</h3>
      <p className={styles.muted}>
        {agreement ? `${agreement} readings agreed on the category.` : 'No readings recorded.'}
        {votes.length > 0 && ` Readings: ${votes.join(', ')}.`}
      </p>
    </>
  );
}

function Related({ bid, relation, fact, labels, hrefFor }: Ctx & { relation: Relation }) {
  const reject = useRejectRelation(bid);
  const end = otherEnd(relation, fact.fact_id);
  const other = useFact(bid, end.factId);
  return (
    <li>
      <span className={styles.link}>
        <Chip tone="info">{kindWords(relation.kind)}</Chip>
        {end.factId ? <Link to={hrefFor(end.factId)}>{other.data?.text ?? end.factId}</Link> : <span className={styles.muted}>a passage of another document</span>}
        {other.data && <span className={styles.muted}>({labelOf(labels, other.data.doc_no)})</span>}
        <Button variant="secondary" isQuiet isDisabled={reject.isPending} onPress={() => reject.mutate(relation.id)} aria-label={`Reject this link: ${kindWords(relation.kind)}`}>Reject</Button>
      </span>
      {reject.isError && <InlineError title="Could not reject the link" error={reject.error} />}
    </li>
  );
}

/** The statements elsewhere that confirm, change or contradict this one, each with a way to reject the link. */
export function Elsewhere(ctx: Ctx) {
  const relations = relationsOf(ctx.fact);
  if (!relations.length) return null;
  return (
    <>
      <h3 className={styles.h}>Stated elsewhere</h3>
      <ul className={styles.list}>{relations.map((r) => <Related key={r.id} {...ctx} relation={r} />)}</ul>
    </>
  );
}

export function OpenConflicts({ bid, fact }: { bid: string; fact: Fact }) {
  const ids = conflictIdsOf(fact);
  if (!ids.length) return null;
  return (
    <>
      <h3 className={styles.h}>Conflicts</h3>
      <ul className={styles.list}>{ids.map((id) => <li key={id}><Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(id)}`}>See this conflict</Link></li>)}</ul>
    </>
  );
}
