import { Link } from 'react-router';
import { useFact } from '../api/factQueries';
import { useFactHref } from '../facts/useFactHref';
import { SHORT, pageText } from '../lib/factsView';
import styles from './Markdown.module.css';

/** A fact in the chat as a small link: "Req · page 4", its words as the tooltip. */
export function CiteChip({ bid, id }: { bid: string; id: string }) {
  const f = useFact(bid, id).data;
  const hrefFor = useFactHref(bid);
  const label = f ? [SHORT[f.category] ?? f.category, pageText(f.citations[0])].filter(Boolean).join(' · ') : 'fact';
  return <Link to={hrefFor(id)} className={styles.chip} title={f ? f.text : id} aria-label={`Open fact ${id}`}>{label}</Link>;
}
