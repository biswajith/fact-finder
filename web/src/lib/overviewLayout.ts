// The Overview's layout: its cards in order, each half or full width, and the ones hidden. Every change here returns a new
// layout; the page saves it to the bid. Nothing here knows about React.

export type Width = 'half' | 'full';
export interface LayoutCard { key: string; width: Width }
export interface Layout { cards: LayoutCard[]; hidden: string[] }

/** The four count tiles are a card like the summaries; this is the name the editor gives them. */
export const TILES = 'tiles';
const TITLES: Record<string, string> = { [TILES]: 'Counts', dates: 'Key dates' };

/** The card's name in the editor: the summary's own title when there is one. */
export const cardTitle = (key: string, titles: Map<string, string>): string => titles.get(key) ?? TITLES[key] ?? key;

/** Until the bid's layout arrives: the counts and Key dates across the top, then the cards in the order a bid manager reads them. */
export const DEFAULT_LAYOUT: Layout = {
  cards: [TILES, 'dates', 'submission', 'gates', 'buyer', 'scoring', 'contract', 'requirements', 'questions']
    .map((key): LayoutCard => ({ key, width: key === TILES || key === 'dates' ? 'full' : 'half' })),
  hidden: [],
};

/** The cards to draw: the counts always, a summary card only when the server sent that section, a widget when the bid has it. */
export const drawn = (l: Layout, sections: { key: string }[], widgets: { id: string }[] = []): LayoutCard[] =>
  l.cards.filter((c) => c.key === TILES || sections.some((s) => s.key === c.key) || widgets.some((w) => w.id === c.key));

const indexOf = (l: Layout, key: string): number => l.cards.findIndex((c) => c.key === key);

/** Put `key` where `before` is now (the end when `before` is null). Dropping a card on itself changes nothing. */
export function moveBefore(l: Layout, key: string, before: string | null): Layout {
  const card = l.cards[indexOf(l, key)];
  if (!card || key === before) return l;
  const rest = l.cards.filter((c) => c.key !== key);
  const at = before === null ? rest.length : rest.findIndex((c) => c.key === before);
  if (at < 0) return l;
  return { ...l, cards: [...rest.slice(0, at), card, ...rest.slice(at)] };
}

/** One step earlier (-1) or later (+1); at either end it stays. */
export function moveBy(l: Layout, key: string, step: -1 | 1): Layout {
  const i = indexOf(l, key);
  const j = i + step;
  if (i < 0 || j < 0 || j >= l.cards.length) return l;
  const cards = [...l.cards];
  [cards[i], cards[j]] = [cards[j], cards[i]];
  return { ...l, cards };
}

export const canMove = (l: Layout, key: string, step: -1 | 1): boolean => {
  const j = indexOf(l, key) + step;
  return indexOf(l, key) >= 0 && j >= 0 && j < l.cards.length;
};

export const setWidth = (l: Layout, key: string, width: Width): Layout =>
  ({ ...l, cards: l.cards.map((c) => (c.key === key ? { ...c, width } : c)) });

export function hide(l: Layout, key: string): Layout {
  if (indexOf(l, key) < 0) return l;
  return { cards: l.cards.filter((c) => c.key !== key), hidden: [...l.hidden, key] };
}

/** A hidden card comes back at the end, half width (the counts and the dates full, as they start). */
export function show(l: Layout, key: string): Layout {
  if (!l.hidden.includes(key)) return l;
  const width = DEFAULT_LAYOUT.cards.find((c) => c.key === key)?.width ?? 'half';
  return { cards: [...l.cards, { key, width }], hidden: l.hidden.filter((k) => k !== key) };
}

/** What the server is sent: only the order, the widths and the hidden list. */
export const toBody = (l: Layout): Layout => ({ cards: l.cards.map(({ key, width }) => ({ key, width })), hidden: [...l.hidden] });
