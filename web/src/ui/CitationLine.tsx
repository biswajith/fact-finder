import type { Citation } from '../api/types';
import { pageText } from '../lib/factsView';
import { Chip, LevelChip } from './Chip';
import { citeTag } from '../lib/exhibitsView';
import styles from './CitationLine.module.css';

/** One citation: the document's short label, the page and section, and the words quoted. */
export function CitationLine({ c, label }: { c: Citation; label: string }) {
  const where = [pageText(c), c.section].filter(Boolean).join(', ');
  return (
    <div className={styles.cite}>
      <div className={styles.meta}>
        <LevelChip level={c.level} />
        <span className={styles.doc}>{label}</span>
        {where && <span className={styles.page}>{where}</span>}
        {c.visibility === 'internal' && <Chip tone="internal" title="An internal document: left out of the external CSV">Internal</Chip>}
        {citeTag(c) && <Chip tone={c.picture ? 'info' : 'accent'} title={c.picture ? "The model's reading of a picture, not the document's words" : undefined}>{citeTag(c)}</Chip>}
      </div>
      {c.text && <blockquote className={c.picture ? `${styles.quote} ${styles.read}` : styles.quote}>{c.text}</blockquote>}
    </div>
  );
}
