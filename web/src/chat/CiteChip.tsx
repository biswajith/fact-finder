import { Link } from 'react-router';
import { useFact } from '../api/factQueries';
import { useBid } from '../api/queries';
import { useFactHref } from '../facts/useFactHref';
import { SHORT, chipLabel, docLabels } from '../lib/factsView';
import styles from './Markdown.module.css';

/** A fact in the chat as a small link: "RFP p7.6" (document and unit ID), its category and words as the tooltip. Without a known citation it says the category. */
export function CiteChip({ bid, id }: { bid: string; id: string }) {
  const f = useFact(bid, id).data;
  const docs = useBid(bid).data?.documents;
  const hrefFor = useFactHref(bid);
  const category = f ? SHORT[f.category] ?? f.category : '';
  const label = chipLabel(f, docLabels(docs ?? []));
  return <Link to={hrefFor(id)} className={styles.chip} title={f ? `${category}: ${f.text}` : id} aria-label={`Open fact ${id}`}>{label}</Link>;
}
