import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { useFact } from '../api/factQueries';
import { useBid, useBids } from '../api/queries';
import { SHORT, chipLabel, docLabels, labelOf, pageText } from '../lib/factsView';
import md from '../chat/Markdown.module.css';
import styles from './HomeChat.module.css';

/** The name of a bid the list has; `gone` once the list is loaded and does not have it. */
export function useBidName(bid: string): { name: string; gone: boolean } {
  const rows = useBids().data;
  const row = rows?.find((b) => b.bid_id === bid);
  return { name: row?.name ?? bid, gone: rows !== undefined && !row };
}

/** What the hover card of a cite shows: the words the fact rests on, and where they are. Read only when the card is shown. */
function FactCard({ bid, factId }: { bid: string; factId: string }) {
  const fact = useFact(bid, factId).data;
  const docs = useBid(bid).data?.documents;
  if (!fact) return <span className={styles.hover} role="tooltip">Loading the fact...</span>;
  const c = fact.citations.find((x) => x.text.trim()) ?? fact.citations[0];
  const where = c ? [labelOf(docLabels(docs ?? []), c.doc_no), pageText(c)].filter(Boolean).join(', ') : '';
  return (
    <span className={styles.hover} role="tooltip">
      <span className={styles.quote}>{c?.text.trim() || fact.text}</span>
      {where && <span className={styles.where}>{where}</span>}
    </span>
  );
}

/** A fact of a bid in an answer: a chip "Durham · RFP p7.6" that opens the fact in its bid, with a hover card of the fact. A cite to a deleted bid says so. */
export function HomeCite({ bid, factId }: { bid: string; factId: string }) {
  const { name, gone } = useBidName(bid);
  const [shown, setShown] = useState(false);
  const f = useFact(gone ? '' : bid, factId).data;
  const docs = useBid(bid).data?.documents;
  if (gone) return <span className={styles.goneCite} title={`${bid} was deleted`}>{`${bid} · bid is gone`}</span>;
  const category = f ? SHORT[f.category] ?? f.category : '';
  const label = [name, chipLabel(f, docLabels(docs ?? []))].filter(Boolean).join(' · ');
  return (
    <span className={styles.cite} onMouseEnter={() => setShown(true)} onMouseLeave={() => setShown(false)} onFocus={() => setShown(true)} onBlur={() => setShown(false)}>
      <Link to={`/bids/${bid}/facts?fact=${encodeURIComponent(factId)}`} className={md.chip} aria-label={`Open fact ${factId} in ${name}`} title={f ? `${category}: ${f.text}` : undefined}>{label}</Link>
      {shown && <FactCard bid={bid} factId={factId} />}
    </span>
  );
}

/** "Open Durham to change this": a button that goes into the bid. A deleted bid says so. */
export function HomeOpen({ bid }: { bid: string }) {
  const { name, gone } = useBidName(bid);
  const navigate = useNavigate();
  if (gone) return <p className={styles.small}>{bid} · bid is gone</p>;
  return <div><button type="button" className={styles.open} onClick={() => void navigate(`/bids/${bid}`)}>Open {name}</button></div>;
}
