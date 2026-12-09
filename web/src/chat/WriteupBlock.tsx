// A summary the chat wrote (DECISIONS 9.36), drawn from what the server checked and stored, never from the model's own
// text: sections with their lead-ins, the picture or table under the section it explains, and what was checked.
import { Link } from 'react-router';
import { useWriteup } from '../api/chatQueries';
import { useBid } from '../api/queries';
import type { Writeup } from '../api/types';
import { docLabels, labelOf } from '../lib/factsView';
import { Chip } from '../ui/Chip';
import { PictureCard, PictureImage, TableFigure } from '../ui/Exhibits';
import { CiteChip } from './CiteChip';
import { PinActions } from './PinActions';
import styles from './WriteupBlock.module.css';

type Section = Writeup['sections'][number];
type Exhibit = Section['exhibits'][number];

function Shown({ bid, e, labels, wide }: { bid: string; e: Exhibit; labels: Map<number, string>; wide: boolean }) {
  const where = labelOf(labels, e.doc_no);
  if (e.kind === 'table') return <TableFigure bid={bid} docNo={e.doc_no} row={e.row} marked={[]} where={where} ids={false} startOpen />;
  if (!wide) return <PictureCard bid={bid} docNo={e.doc_no} picture={e.picture} where={`${where}, ${e.label}`} />;
  return (
    <figure className={styles.picture} aria-label={`Picture: ${where}, ${e.label}`}>
      <PictureImage bid={bid} docNo={e.doc_no} picture={e.picture} alt={`${where}: ${e.label}`} />
      <figcaption><strong>{where}</strong> · {e.label} <Chip tone="info">read from a picture</Chip></figcaption>
    </figure>
  );
}

function OneSection({ bid, s, labels, wide, titled }: { bid: string; s: Section; labels: Map<number, string>; wide: boolean; titled: boolean }) {
  return (
    <section className={styles.section} aria-label={s.heading}>
      {titled && <h4 className={styles.h}>{s.heading}</h4>}
      <p className={styles.text}>
        {s.text}
        {!s.checked && <> <Chip tone="warn" title="A figure in this section was not found in the facts it cites">Unchecked</Chip></>}
        {' '}{s.fact_ids.map((id) => <CiteChip key={id} bid={bid} id={id} />)}
      </p>
      {s.exhibits.map((e) => <Shown key={`${e.kind}${e.doc_no}${e.picture}${e.row}`} bid={bid} e={e} labels={labels} wide={wide} />)}
    </section>
  );
}

/** What was checked, in one line. */
function Checks({ w }: { w: Writeup }) {
  const c = w.checks;
  const unchecked = w.sections.filter((s) => !s.checked).length;
  return (
    <span className={styles.checks}>
      {unchecked === 0 ? <span className={styles.ok}>✓ Checked: every figure is in the facts cited</span>
        : <Chip tone="warn">{unchecked} section{unchecked > 1 ? 's' : ''} unchecked</Chip>}
      {c.confirmed + c.corrected > 0 && <span>{c.confirmed + c.corrected} comparison{c.confirmed + c.corrected > 1 ? 's' : ''} recomputed from the table{c.corrected ? `, ${c.corrected} corrected` : ''}</span>}
      {c.from_pictures > 0 && <span><Chip tone="info">read from a picture</Chip> {c.from_pictures} section{c.from_pictures > 1 ? 's' : ''}</span>}
    </span>
  );
}

/** The write-up as plain text, for the clipboard. */
export const writeupText = (w: Writeup): string => [w.title, ...w.sections.flatMap((s) => ['', s.heading, s.text])].join('\n');

interface BlockProps {
  bid: string; writeupId: string;
  wide?: boolean; // it has the whole page: pictures shown large
  pinnable?: boolean; // in the chat: it can be pinned to the Overview or kept in the library
  inCard?: boolean; // on an Overview widget: the card has the title, what was checked and the links; one section has no heading of its own
}

/** Under a write-up outside an Overview card: what was checked, then pin, open and copy. */
function Foot({ bid, w, wide, pinnable }: { bid: string; w: Writeup; wide: boolean; pinnable: boolean }) {
  return (
    <footer className={styles.foot}>
      <Checks w={w} />
      <span className={styles.actions}>
        {pinnable && <PinActions bid={bid} stored={{ writeup_id: w.id }} />}
        {!wide && <Link to={`/bids/${bid}/summaries/${w.id}`}>Open as a page</Link>}
        <button type="button" className={styles.copy} onClick={() => void navigator.clipboard.writeText(writeupText(w))}>Copy</button>
      </span>
    </footer>
  );
}

/** The document labels of the bid, for "Req doc, page 4". */
const useLabels = (bid: string) => docLabels(useBid(bid).data?.documents ?? []);

/** The summary `writeupId` of the bid. */
export function WriteupBlock({ bid, writeupId, wide = false, pinnable = false, inCard = false }: BlockProps) {
  const q = useWriteup(bid, writeupId);
  const labels = useLabels(bid);
  if (q.isPending) return <p className={styles.muted}>Loading the summary…</p>;
  if (!q.data) return <p className={styles.muted}>This summary is not available.</p>;
  const w = q.data;
  return (
    <article className={inCard ? styles.inCard : styles.writeup} aria-label={`Summary: ${w.title}`}>
      {!inCard && <h3 className={styles.title}>{w.title}</h3>}
      {w.sections.map((s) => <OneSection key={s.heading} bid={bid} s={s} labels={labels} wide={wide} titled={!inCard || w.sections.length > 1} />)}
      {!inCard && <Foot bid={bid} w={w} wide={wide} pinnable={pinnable} />}
    </article>
  );
}
