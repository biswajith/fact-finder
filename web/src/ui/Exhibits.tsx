// A picture beside what the model read off it, and a whole table with the cited rows marked (DECISIONS 1.16). Shared by
// the fact detail, the Overview, the chat and a document's details.
import { useState } from 'react';
import { ActionButton } from '@adobe/react-spectrum';
import { pictureUrl, usePictures, useTable } from '../api/exhibitQueries';
import type { WholeTable } from '../api/types';
import { FOLD_ROWS, kindWords } from '../lib/exhibitsView';
import { Chip } from './Chip';
import styles from './Exhibits.module.css';

interface PictureProps { bid: string; docNo: number; picture: string; where: string }

/** The picture alone, as an image of the uploaded file; `small` for a thumbnail. */
export function PictureImage({ bid, docNo, picture, alt, small }: { bid: string; docNo: number; picture: string; alt: string; small?: boolean }) {
  const [missing, setMissing] = useState(false);
  if (missing) return <p className={styles.muted}>The picture is not available.</p>;
  return <img className={small ? styles.thumb : styles.img} src={pictureUrl(bid, docNo, picture)} alt={alt} onError={() => setMissing(true)} />;
}

/** The picture beside its reading, the lines in `marked` highlighted: a reader checks the reading against the picture. */
export function PictureWithReading({ bid, docNo, picture, where, marked }: PictureProps & { marked: string[] }) {
  const p = usePictures(bid, docNo).data?.pictures.find((x) => x.id === picture);
  const what = p?.kind ? `${kindWords(p.kind)}${p.title ? `: ${p.title}` : ''}` : 'picture';
  return (
    <figure className={styles.box} aria-label={`The picture: ${where}`}>
      <figcaption className={styles.cap}>
        <strong>The picture</strong><span className={styles.muted}>{where} · {what}</span>
        <a className={styles.right} href={pictureUrl(bid, docNo, picture)} target="_blank" rel="noreferrer">Open full size</a>
      </figcaption>
      <div className={styles.split}>
        <div className={styles.pane}><PictureImage bid={bid} docNo={docNo} picture={picture} alt={`${where}: ${what}`} /></div>
        <div>
          <p className={styles.note}>What the model read ({p?.lines.length ?? 0} lines).{marked.length > 0 && ' Marked: the lines this fact uses.'}</p>
          <ol className={styles.lines}>
            {(p?.lines ?? []).map((l) => <li key={l.id} className={marked.includes(l.id) ? styles.hit : undefined} aria-current={marked.includes(l.id) ? 'true' : undefined}><span className={styles.id}>{l.id}</span>{l.text}</li>)}
          </ol>
        </div>
      </div>
      <p className={styles.muted}>The reading is the model&rsquo;s words, not the document&rsquo;s. Check it against the picture before you rely on it.</p>
    </figure>
  );
}

/** A picture as a small card: the thumbnail, where it is from, and a link to open it. */
export function PictureCard({ bid, docNo, picture, where }: PictureProps) {
  return (
    <figure className={styles.card} aria-label={`Picture: ${where}`}>
      <PictureImage bid={bid} docNo={docNo} picture={picture} alt={`Picture, ${where}`} small />
      <figcaption>
        <strong>From {where}</strong><br />
        <Chip tone="info">read from a picture</Chip><br />
        <a href={pictureUrl(bid, docNo, picture)} target="_blank" rel="noreferrer">Open</a>
      </figcaption>
    </figure>
  );
}

interface TableProps { bid: string; docNo: number; row: string; marked: string[]; where: string; startOpen?: boolean; ids?: boolean }

const pagesWords = (t: WholeTable): string => (t.pages.length > 1 ? `pages ${t.pages.join(' and ')}` : `page ${t.pages[0]}`);

/** Where a table is from, its pages and its size, as one muted line. */
const tableWhere = (where: string, t: WholeTable | undefined): string => [where, t && pagesWords(t), t && `${t.rows.length} rows`].filter(Boolean).join(' · ');

function TableRows({ t, marked, ids }: { t: WholeTable; marked: string[]; ids: boolean }) {
  const newPage = (i: number): boolean => i > 0 && t.rows[i].page !== t.rows[i - 1].page;
  return (
    <div className={styles.scroll}>
      <table className={styles.grid}>
        <thead><tr>{ids && <th>Unit</th>}{t.header.map((h) => <th key={h}>{h}</th>)}</tr></thead>
        <tbody>
          {t.rows.map((r, i) => {
            const hit = marked.includes(r.id);
            return (
              <tr key={r.id} className={hit ? styles.hit : undefined} aria-current={hit ? 'true' : undefined}>
                {ids && <td className={styles.id}>{r.id}{newPage(i) && <span className={styles.muted}> (page {r.page})</span>}</td>}
                {r.cells.map((c, k) => <td key={k}>{c}</td>)}
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** The whole table a row is in, the cited rows marked; folded when it is long (or when `startOpen` is false). */
export function TableFigure({ bid, docNo, row, marked, where, startOpen, ids = true }: TableProps) {
  const [open, setOpen] = useState<boolean | null>(startOpen ?? null);
  const t = useTable(bid, docNo, row, open !== false).data;
  const shown = open ?? (!t || t.rows.length <= FOLD_ROWS);
  const title = t?.caption || 'The whole table';
  return (
    <figure className={styles.box} aria-label={`Table: ${title}`}>
      <figcaption className={styles.cap}>
        <strong>{title}</strong><span className={styles.muted}>{tableWhere(where, t)}</span>
        <ActionButton isQuiet UNSAFE_className={styles.right} onPress={() => setOpen(!shown)}>{shown ? 'Hide' : 'Show the whole table'}</ActionButton>
      </figcaption>
      {shown && t && <TableRows t={t} marked={marked} ids={ids} />}
    </figure>
  );
}
