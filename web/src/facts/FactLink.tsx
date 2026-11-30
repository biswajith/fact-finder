import { Link } from 'react-router';
import { useFact } from '../api/factQueries';
import { factsLink, labelOf } from '../lib/factsView';
import { LevelChip } from '../ui/Chip';
import styles from './FactLink.module.css';

/** A fact named by its id, drawn as its words and the document it is from, linking to the fact. */
export function FactLink({ bid, id, labels }: { bid: string; id: string; labels: Map<number, string> }) {
  const q = useFact(bid, id);
  const f = q.data;
  return (
    <Link to={factsLink(bid, { fact: id })} className={styles.link}>
      {f ? <LevelChip level={f.level} /> : <span />}
      <span className={styles.text}>{f ? f.text : id}</span>
      {f && <span className={styles.doc}>{labelOf(labels, f.doc_no)}</span>}
    </Link>
  );
}
