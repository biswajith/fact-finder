import { Chip, LevelChip } from './Chip';
import { docName, type Citation } from '../durham';
import { pageText } from '../factsView';
import styles from './CitationLine.module.css';

export function CitationLine({ c }: { c: Citation }) {
  return (
    <div className={styles.cite}>
      <div className={styles.meta}>
        <LevelChip level={c.level} />
        <span className={styles.doc}>{docName(c.doc_no)}</span>
        <span className={styles.page}>{pageText(c)}{c.section ? `${pageText(c) ? ', ' : ''}${c.section}` : ''}</span>
        {c.visibility === 'internal' && <Chip tone="internal" title="An internal document: left out of the external CSV">Internal</Chip>}
      </div>
      {c.text && <blockquote className={styles.quote}>{c.text}</blockquote>}
    </div>
  );
}
