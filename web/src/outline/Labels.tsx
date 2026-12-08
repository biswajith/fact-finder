// The outline's item labels drawn as links to their facts on the facts page. The page provides the label → facts lookup once (from
// every item of the stored outline); a label it has no facts for is plain text.
import { Fragment, createContext, useContext, type ReactNode } from 'react';
import { Link } from 'react-router';
import { factsLink } from '../lib/factsView';
import type { Piece } from '../lib/outlinePageView';
import styles from './OutlinePage.module.css';

interface Facts { bid: string; ids: Map<string, string[]> }

const FactsOfLabels = createContext<Facts>({ bid: '', ids: new Map() });

export function LabelFacts({ bid, ids, children }: Facts & { children: ReactNode }) {
  return <FactsOfLabels.Provider value={{ bid, ids }}>{children}</FactsOfLabels.Provider>;
}

/** One label: a link to its fact; with several facts, a link to the first and small numbered links to the others. */
export function Label({ label }: { label: string }) {
  const { bid, ids } = useContext(FactsOfLabels);
  const facts = ids.get(label) ?? [];
  if (!facts.length) return <>{label}</>;
  const n = facts.length;
  return (
    <>
      <Link to={factsLink(bid, { fact: facts[0] })} aria-label={n === 1 ? `${label}: open the fact` : `${label}: open fact 1 of ${n}`}>{label}</Link>
      {facts.slice(1).map((id, i) => (
        <Link key={id} to={factsLink(bid, { fact: id })} className={styles.more} aria-label={`${label}, fact ${i + 2} of ${n}`}>{i + 2}</Link>
      ))}
    </>
  );
}

/** A line of words and labels. */
export function Pieces({ of }: { of: Piece[] }) {
  return <>{of.map((x, i) => (typeof x === 'string' ? <Fragment key={i}>{x}</Fragment> : <Label key={i} label={x.label} />))}</>;
}
