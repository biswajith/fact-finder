import { useEffect, useState } from 'react';
import { Item, Picker } from '@adobe/react-spectrum';
import type { Citation } from '../api/types';
import { labelOf } from '../lib/factsView';
import styles from './FactDetail.module.css';

export interface PageChoice { key: string; docNo: number; page: number; name: string }

/** The pages a fact cites in documents that have a PDF, once each. */
export function pageChoices(citations: Citation[], pdfs: Set<number>, labels: Map<number, string>): PageChoice[] {
  const seen = new Map<string, PageChoice>();
  for (const c of citations) {
    if (!c.page || !pdfs.has(c.doc_no)) continue;
    const key = `${c.doc_no}:${c.page}`;
    if (!seen.has(key)) seen.set(key, { key, docNo: c.doc_no, page: c.page, name: `${labelOf(labels, c.doc_no)}, page ${c.page_label || c.page}` });
  }
  return [...seen.values()];
}

const src = (bid: string, p: PageChoice, factId: string) => `/api/bids/${bid}/documents/${p.docNo}/pages/${p.page}.png?fact_id=${encodeURIComponent(factId)}`;

/** The cited page as an image with the cited words marked. */
export function PageImage({ bid, factId, choices }: { bid: string; factId: string; choices: PageChoice[] }) {
  const [key, setKey] = useState(choices[0]?.key ?? '');
  const [state, setState] = useState<'loading' | 'ok' | 'missing'>('loading');
  useEffect(() => setState('loading'), [key, factId]);
  const chosen = choices.find((c) => c.key === key) ?? choices[0];
  if (!chosen) return null;
  return (
    <div>
      {choices.length > 1 && (
        <Picker label="Page" selectedKey={chosen.key} onSelectionChange={(k) => setKey(String(k))}>
          {choices.map((c) => <Item key={c.key}>{c.name}</Item>)}
        </Picker>
      )}
      {state === 'missing' && <p className={styles.muted}>The page image is not available. Only the cited text is shown.</p>}
      {state === 'loading' && <p className={styles.muted}>Loading the page image...</p>}
      <img className={state === 'ok' ? styles.page : styles.hidden} src={src(bid, chosen, factId)} alt={`${chosen.name}, with the cited text marked`}
        onLoad={() => setState('ok')} onError={() => setState('missing')} />
    </div>
  );
}
