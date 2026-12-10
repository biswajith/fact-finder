// The Overview's layout: its cards in two columns, each in order, and the ones hidden. Every change here returns a new
// layout; the page saves it to the bid. Nothing here knows about React. The counts are not a card: they stay on top.

export type Columns = [string[], string[]];
export interface Layout { columns: Columns; hidden: string[] }
export type Step = 'up' | 'down' | 'left' | 'right';

const TITLES: Record<string, string> = { dates: 'Key dates' };

/** The card's name in the editor: the card's own title when there is one. */
export const cardTitle = (key: string, titles: Map<string, string>): string => titles.get(key) ?? TITLES[key] ?? key;

/** Until the bid's layout arrives: the same default as the server's (`summaries/layout.py`). */
export const DEFAULT_LAYOUT: Layout = {
  columns: [['dates', 'gates', 'buyer', 'scoring'], ['submission', 'requirements', 'contract', 'questions']],
  hidden: [],
};

/** The cards in the order they read down the one column: across the two columns, row by row (first of the left, first of the
 *  right, second of the left, ...), as the server reads them (`summaries/arrangement.py` `reading_order`). Hidden cards are skipped. */
export function readingOrder(l: Layout): string[] {
  const out: string[] = [];
  for (let i = 0; i < Math.max(l.columns[0].length, l.columns[1].length); i++) {
    for (const col of l.columns) if (i < col.length && !l.hidden.includes(col[i])) out.push(col[i]);
  }
  return out;
}

/** Which column the card is in, and where; null when it is not shown. */
export function find(l: Layout, key: string): { col: 0 | 1; at: number } | null {
  for (const col of [0, 1] as const) {
    const at = l.columns[col].indexOf(key);
    if (at >= 0) return { col, at };
  }
  return null;
}

/** Put `key` in column `col` at `at` (counted without the card itself; past the end means the foot). */
export function moveTo(l: Layout, key: string, col: 0 | 1, at: number): Layout {
  const from = find(l, key);
  if (!from) return l;
  const cols: Columns = [l.columns[0].filter((k) => k !== key), l.columns[1].filter((k) => k !== key)];
  const i = Math.max(0, Math.min(at, cols[col].length));
  if (from.col === col && from.at === i) return l;
  cols[col] = [...cols[col].slice(0, i), key, ...cols[col].slice(i)];
  return { ...l, columns: cols };
}

/** One step: up or down its column, or across to the other column at the same height. At an edge it stays. */
export function moveBy(l: Layout, key: string, step: Step): Layout {
  const from = find(l, key);
  if (!from) return l;
  if (step === 'up') return from.at === 0 ? l : moveTo(l, key, from.col, from.at - 1);
  if (step === 'down') return from.at === l.columns[from.col].length - 1 ? l : moveTo(l, key, from.col, from.at + 1);
  const col = step === 'left' ? 0 : 1;
  return col === from.col ? l : moveTo(l, key, col, from.at);
}

/** One place down or up the one-column reading order: the card swaps seats with its neighbour in that order (`order`, the cards
 *  drawn; the layout's reading order when not given). The two columns keep their shape, hidden cards keep their place, and the first
 *  card up or the last card down changes nothing. */
export function moveInReading(l: Layout, key: string, dir: 'up' | 'down', order: readonly string[] = readingOrder(l)): Layout {
  const at = order.indexOf(key);
  const other = order[at + (dir === 'up' ? -1 : 1)];
  const a = find(l, key);
  const b = other === undefined ? null : find(l, other);
  if (at < 0 || !a || !b) return l;
  const columns: Columns = [[...l.columns[0]], [...l.columns[1]]];
  columns[a.col][a.at] = other;
  columns[b.col][b.at] = key;
  return { ...l, columns };
}

/** The column a card shown again, or a new one, goes to: the one with fewer cards (the left on a tie). */
const shorter = (l: Layout): 0 | 1 => (l.columns[1].length < l.columns[0].length ? 1 : 0);

/** Hide a card; one the assistant keeps always shown (`locked`) stays where it is. */
export function hide(l: Layout, key: string, locked: readonly string[] = []): Layout {
  if (!find(l, key) || locked.includes(key)) return l;
  return { columns: [l.columns[0].filter((k) => k !== key), l.columns[1].filter((k) => k !== key)], hidden: [...l.hidden, key] };
}

/** A hidden card comes back at the foot of the shorter column. */
export function show(l: Layout, key: string): Layout {
  if (!l.hidden.includes(key)) return l;
  const col = shorter(l);
  const columns: Columns = [[...l.columns[0]], [...l.columns[1]]];
  columns[col].push(key);
  return { columns, hidden: l.hidden.filter((k) => k !== key) };
}

/** What the server is sent: only the columns and the hidden list. */
export const toBody = (l: Layout): Layout => ({ columns: [[...l.columns[0]], [...l.columns[1]]], hidden: [...l.hidden] });

/** Whether two layouts are the same columns in the same order and the same hidden cards. */
export const sameLayout = (a: Layout, b: Layout): boolean => JSON.stringify(toBody(a)) === JSON.stringify(toBody(b));
