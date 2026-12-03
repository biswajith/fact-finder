import { describe, expect, it } from 'vitest';
import { DEFAULT_LAYOUT, canMove, cardTitle, drawn, hide, moveBefore, moveBy, setWidth, show, toBody, type Layout } from './overviewLayout';

const L: Layout = {
  cards: [{ key: 'tiles', width: 'full' }, { key: 'dates', width: 'full' }, { key: 'submission', width: 'half' }, { key: 'gates', width: 'half' }],
  hidden: ['contract'],
};
const order = (l: Layout) => l.cards.map((c) => c.key);

describe('moving a card', () => {
  it('drops it before another card', () => {
    expect(order(moveBefore(L, 'gates', 'tiles'))).toEqual(['gates', 'tiles', 'dates', 'submission']);
    expect(order(moveBefore(L, 'tiles', 'gates'))).toEqual(['dates', 'submission', 'tiles', 'gates']);
  });
  it('drops it at the end', () => {
    expect(order(moveBefore(L, 'tiles', null))).toEqual(['dates', 'submission', 'gates', 'tiles']);
  });
  it('changes nothing when dropped on itself or with an unknown key', () => {
    expect(moveBefore(L, 'dates', 'dates')).toBe(L);
    expect(moveBefore(L, 'nope', 'dates')).toBe(L);
    expect(moveBefore(L, 'dates', 'nope')).toBe(L);
  });
  it('moves one step and stays at the ends', () => {
    expect(order(moveBy(L, 'submission', -1))).toEqual(['tiles', 'submission', 'dates', 'gates']);
    expect(moveBy(L, 'tiles', -1)).toBe(L);
    expect(moveBy(L, 'gates', 1)).toBe(L);
    expect([canMove(L, 'tiles', -1), canMove(L, 'tiles', 1), canMove(L, 'gates', 1)]).toEqual([false, true, false]);
  });
});

describe('width, hiding and showing', () => {
  it('sets one card full width', () => {
    expect(setWidth(L, 'gates', 'full').cards[3]).toEqual({ key: 'gates', width: 'full' });
  });
  it('hides a card and brings it back at the end', () => {
    const h = hide(L, 'submission');
    expect(order(h)).toEqual(['tiles', 'dates', 'gates']);
    expect(h.hidden).toEqual(['contract', 'submission']);
    const s = show(h, 'contract');
    expect(s.cards.at(-1)).toEqual({ key: 'contract', width: 'half' });
    expect(s.hidden).toEqual(['submission']);
    expect(show(hide(L, 'tiles'), 'tiles').cards.at(-1)).toEqual({ key: 'tiles', width: 'full' });
  });
  it('ignores a card that is not there', () => {
    expect(hide(L, 'contract')).toBe(L);
    expect(show(L, 'gates')).toBe(L);
  });
});

it('names a card by its summary title, else its own name', () => {
  const titles = new Map([['gates', 'Go/no-go gates']]);
  expect([cardTitle('gates', titles), cardTitle('tiles', titles), cardTitle('dates', titles), cardTitle('x', titles)])
    .toEqual(['Go/no-go gates', 'Counts', 'Key dates', 'x']);
});

it('sends only the layout', () => {
  const extra = { ...L, saved: true } as Layout;
  expect(toBody(extra)).toEqual({ cards: L.cards, hidden: ['contract'] });
});

it('starts with the counts and Key dates full width, and draws only the sections the server sent', () => {
  expect(DEFAULT_LAYOUT.cards.slice(0, 3)).toEqual([{ key: 'tiles', width: 'full' }, { key: 'dates', width: 'full' }, { key: 'submission', width: 'half' }]);
  expect(drawn(DEFAULT_LAYOUT, [{ key: 'gates' }, { key: 'dates' }]).map((c) => c.key)).toEqual(['tiles', 'dates', 'gates']);
});

it('draws a widget card the bid has, and not one it no longer has', () => {
  const l: Layout = { cards: [{ key: 'tiles', width: 'full' }, { key: 'wg_1', width: 'half' }, { key: 'wg_2', width: 'half' }], hidden: [] };
  expect(drawn(l, [], [{ id: 'wg_2' }]).map((c) => c.key)).toEqual(['tiles', 'wg_2']);
});
