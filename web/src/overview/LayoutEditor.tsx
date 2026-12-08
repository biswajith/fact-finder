// Customize: the Overview's two columns, each card cut to its title and one line, to drag up or down its column or across
// to the other, or move with the arrow keys; a card can be hidden and shown again. Nothing is saved until Done.
import { Button, ButtonGroup } from '@adobe/react-spectrum';
import DragHandle from '@spectrum-icons/workflow/DragHandle';
import LockClosed from '@spectrum-icons/workflow/LockClosed';
import VisibilityOff from '@spectrum-icons/workflow/VisibilityOff';
import { useEffect, useRef, useState, type DragEvent, type KeyboardEvent, type ReactNode } from 'react';
import { LOCKED_REASON } from '../lib/arrangementView';
import { find, hide, moveBy, moveTo, show, type Layout, type Step } from '../lib/overviewLayout';
import { PageHead } from '../ui/PageHead';
import styles from './LayoutEditor.module.css';

const KEYS: Record<string, Step> = { ArrowUp: 'up', ArrowDown: 'down', ArrowLeft: 'left', ArrowRight: 'right' };
const COLUMN_NAMES = ['Left column', 'Right column'];

/** Where a dragged card would land: a column, and the place in it counted without the card. */
interface Spot { col: 0 | 1; at: number }

/** The drag: which card, where it would land, and the handlers that move it there on drop. */
function useDrag(draft: Layout, setDraft: (l: Layout) => void) {
  const [dragging, setDragging] = useState<string | null>(null);
  const [spot, setSpot] = useState<Spot | null>(null);
  const end = () => { setDragging(null); setSpot(null); };
  return {
    dragging, spot, end,
    start: (key: string) => (e: DragEvent) => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', key); setDragging(key); },
    /** Over a card: before it in its top half, after it in its bottom half. */
    over: (key: string) => (e: DragEvent<HTMLElement>) => {
      const at = find(draft, key);
      const from = dragging ? find(draft, dragging) : null;
      if (!at || !from) return;
      e.preventDefault();
      e.stopPropagation();
      const box = e.currentTarget.getBoundingClientRect();
      const after = e.clientY > box.top + box.height / 2 ? 1 : 0;
      const shift = from.col === at.col && from.at < at.at ? -1 : 0; // counted without the dragged card
      setSpot({ col: at.col, at: at.at + after + shift });
    },
    /** Over a column's empty space: its foot. */
    overColumn: (col: 0 | 1) => (e: DragEvent) => { if (dragging) { e.preventDefault(); if (spot?.col !== col) setSpot({ col, at: Infinity }); } },
    drop: (e: DragEvent) => { e.preventDefault(); if (dragging && spot) setDraft(moveTo(draft, dragging, spot.col, spot.at)); end(); },
  };
}

type Drag = ReturnType<typeof useDrag>;

interface CardProps { k: string; title: string; line: string; locked: boolean; drag: Drag; setRef: (el: HTMLLIElement | null) => void; onKey: (e: KeyboardEvent) => void; onHide: () => void }

function EditCard({ k, title, line, locked, drag, setRef, onKey, onHide }: CardProps) {
  return (
    <li ref={setRef} className={`${styles.card} ${drag.dragging === k ? styles.lifted : ''}`} tabIndex={0} draggable
      aria-label={title} aria-describedby="layout-keys"
      onDragStart={drag.start(k)} onDragEnd={drag.end} onDragOver={drag.over(k)} onDrop={drag.drop} onKeyDown={onKey}>
      <span className={styles.grip} aria-hidden><DragHandle size="S" /></span>
      <span className={styles.text}><span className={styles.title}>{title}</span><span className={styles.line}>{line}</span></span>
      {locked
        ? <button type="button" className={styles.hide} disabled aria-label={`Hide ${title} (always shown)`} title={LOCKED_REASON}><LockClosed size="S" /></button>
        : <button type="button" className={styles.hide} aria-label={`Hide ${title}`} onClick={onHide}><VisibilityOff size="S" /></button>}
    </li>
  );
}

/** The cards with the drop line put where the dragged card would land, counting past the dragged card itself. */
function withDropLine(keys: string[], items: ReactNode[], dragging: string | null, at: number): ReactNode[] {
  const line = <li key="drop" className={styles.drop} aria-hidden><span>Drop here</span></li>;
  const out: ReactNode[] = [];
  let seen = 0;
  keys.forEach((k, i) => {
    if (k !== dragging) { if (seen === at) out.push(line); seen++; }
    out.push(items[i]);
  });
  if (at === seen) out.push(line);
  return out;
}

interface ColumnProps { col: 0 | 1; keys: string[]; drag: Drag; card: (k: string) => ReactNode }

function Column({ col, keys, drag, card }: ColumnProps) {
  const rest = keys.filter((k) => k !== drag.dragging).length;
  const at = drag.spot?.col === col ? Math.min(drag.spot.at, rest) : -1;
  return (
    <div className={`${styles.lane} ${drag.spot?.col === col ? styles.target : ''}`} onDragOver={drag.overColumn(col)} onDrop={drag.drop}>
      <h2 className={styles.laneName}>{COLUMN_NAMES[col]}</h2>
      <ol className={styles.list} aria-label={COLUMN_NAMES[col]}>{withDropLine(keys, keys.map(card), drag.dragging, at)}</ol>
      {keys.length === 0 && <p className={styles.emptyLane}>Drag a card here.</p>}
    </div>
  );
}

function Hidden({ keys, title, onShow }: { keys: string[]; title: (k: string) => string; onShow: (k: string) => void }) {
  return (
    <section className={styles.hidden} aria-label="Hidden cards">
      <h2 className={styles.hiddenName}>Hidden</h2>
      {keys.length === 0
        ? <span className={styles.note}>No card is hidden. Hide one with its button here, or from its menu on the Overview.</span>
        : keys.map((k) => (
          <span key={k} className={styles.hiddenCard}>{title(k)}
            <button type="button" className={styles.showBtn} aria-label={`Show ${title(k)}`} onClick={() => onShow(k)}>Show</button>
          </span>
        ))}
      {keys.length > 0 && <span className={styles.note}>A card shown again goes to the foot of the shorter column.</span>}
    </section>
  );
}

interface Props {
  initial: Layout;
  title: (key: string) => string;
  lineOf: (key: string) => string; // the card's one line: "6 rows · from 98 facts"
  counts: ReactNode; // the counts bar, shown fixed above the columns
  locked?: readonly string[]; // cards the assistant keeps shown: they cannot be hidden
  saved: boolean;
  onDone: (l: Layout) => void;
  onCancel: () => void;
  onReset: () => void;
}

export function LayoutEditor({ initial, title, lineOf, counts, locked = [], saved, onDone, onCancel, onReset }: Props) {
  const [draft, setDraft] = useState(initial);
  const [focusKey, setFocusKey] = useState<string | null>(null);
  const refs = useRef(new Map<string, HTMLLIElement>());
  const drag = useDrag(draft, setDraft);
  // a card moved with the keys keeps the focus where it lands
  useEffect(() => { if (focusKey) refs.current.get(focusKey)?.focus(); }, [draft, focusKey]);
  const onKey = (k: string) => (e: KeyboardEvent) => {
    if (KEYS[e.key]) { e.preventDefault(); setDraft(moveBy(draft, k, KEYS[e.key])); setFocusKey(k); }
    if (e.key === 'Delete' || e.key === 'Backspace') { e.preventDefault(); setDraft(hide(draft, k, locked)); }
  };
  const card = (k: string) => (
    <EditCard key={k} k={k} title={title(k)} line={lineOf(k)} locked={locked.includes(k)} drag={drag} onKey={onKey(k)} onHide={() => setDraft(hide(draft, k, locked))}
      setRef={(el) => { if (el) refs.current.set(k, el); else refs.current.delete(k); }} />
  );
  return (
    <>
      <PageHead title="Customize the Overview" sub="Drag a card up or down its column, or across to the other one. Nothing is saved until Done.">
        <Button variant="secondary" style="outline" isDisabled={!saved} onPress={onReset}>Reset to default</Button>
        <ButtonGroup>
          <Button variant="secondary" onPress={onCancel}>Cancel</Button>
          <Button variant="accent" onPress={() => onDone(draft)}>Done</Button>
        </ButtonGroup>
      </PageHead>
      <div className={styles.counts}>{counts}</div>
      <p className={styles.fixed}><LockClosed size="XS" /> The counts always stay at the top.</p>
      <div className={styles.lanes}>
        <Column col={0} keys={draft.columns[0]} drag={drag} card={card} />
        <Column col={1} keys={draft.columns[1]} drag={drag} card={card} />
      </div>
      <Hidden keys={draft.hidden} title={title} onShow={(k) => setDraft(show(draft, k))} />
      <p id="layout-keys" className={styles.keys}>
        Keyboard: focus a card, then <kbd>↑</kbd> <kbd>↓</kbd> to move it in its column, <kbd>←</kbd> <kbd>→</kbd> to move it to the other column, <kbd>Delete</kbd> to hide it.
      </p>
    </>
  );
}
