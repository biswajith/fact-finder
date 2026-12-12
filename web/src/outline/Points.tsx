// What a part must show: numbered points as short headlines, the items each is for, and how far the points cover the part's items.
import { useState } from 'react';
import { coverage, headlineOf, pointText, type Point } from '../lib/outlinePageView';
import type { LivePart } from '../lib/outlineLive';
import { LabelLinks } from './Chips';
import { ItemList } from './ItemRow';
import styles from './outline.module.css';

const MANY = 6;

/** One point: its headline and, quietly, the labels it is for; a click opens its full words. */
function PointRow({ m, i, open, toggle }: { m: Point; i: number; open: boolean; toggle: () => void }) {
  const head = headlineOf(m);
  const shown = open ? m.labels : m.labels.slice(0, MANY);
  return (
    <li>
      <span className={styles.pointNo}>{i + 1}</span>
      <div className={styles.pointBody}>
        <button type="button" className={styles.pointHead} aria-expanded={open} aria-label={`${open ? 'Hide' : 'Show'} the full text of point ${i + 1}: ${head}`} onClick={toggle}>
          <span className={styles.caret} data-open={open} aria-hidden>▸</span><span>{head}</span>
        </button>
        {open && <p className={styles.pointFull}>{pointText(m)}</p>}
        {m.labels.length > 0 && (
          <p className={styles.pointSub}>
            <LabelLinks labels={shown} />{m.labels.length > shown.length && <span>+{m.labels.length - shown.length} more · </span>}
            <span>{m.labels.length} {m.labels.length === 1 ? 'item' : 'items'}</span>
          </p>
        )}
      </div>
    </li>
  );
}

/** The items answered in the part that no point covers, kept behind a toggle. */
function Coverage({ part }: { part: LivePart }) {
  const [show, setShow] = useState(false);
  const { covered, missing } = coverage(part);
  if (!part.items.length) return null;
  return (
    <>
      <p className={styles.coverLine}>
        Covers {covered} of {part.items.length} items answered here.
        {missing.length > 0 && <> <button type="button" className={styles.linkBtn} aria-expanded={show} onClick={() => setShow(!show)}>{show ? 'Hide' : 'Show'} the {missing.length} not covered by any point</button></>}
      </p>
      {show && <ItemList items={missing} label="Items no point covers" />}
    </>
  );
}

/** Kept for the content-outline tool (docs/outline-ui-spec.md). */
export function MustShow({ part }: { part: LivePart }) {
  const pts: Point[] = part.plan?.must_show ?? [];
  const [open, setOpen] = useState<number[]>([]);
  const all = pts.length > 0 && open.length === pts.length;
  const flip = (i: number) => setOpen((o) => (o.includes(i) ? o.filter((x) => x !== i) : [...o, i]));
  return (
    <section className={styles.hero} aria-label="Must show">
      <div className={styles.blockHead}>
        <h3>Must show</h3><span className={styles.count}>{pts.length}</span><span className={styles.grow} />
        {pts.length > 1 && <button type="button" className={styles.linkBtn} onClick={() => setOpen(all ? [] : pts.map((_, i) => i))}>{all ? 'Collapse all' : 'Expand all'}</button>}
      </div>
      {pts.length === 0 && <p className={styles.muted}>The assistant listed no points for this part.</p>}
      <ol className={styles.points}>
        {pts.map((m, i) => <PointRow key={`${part.key}:${i}`} m={m} i={i} open={open.includes(i)} toggle={() => flip(i)} />)}
      </ol>
      <Coverage part={part} />
    </section>
  );
}
