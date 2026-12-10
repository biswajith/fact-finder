import { describe, expect, it } from 'vitest';
import { DEFAULT_LAYOUT, cardTitle, find, hide, moveBy, moveInReading, moveTo, readingOrder, sameLayout, show, toBody, type Layout } from './overviewLayout';

const L: Layout = { columns: [['dates', 'gates', 'buyer'], ['submission', 'scoring']], hidden: ['contract'] };

describe('moving a card', () => {
  it('drops it at a place in either column', () => {
    expect(moveTo(L, 'buyer', 0, 0).columns).toEqual([['buyer', 'dates', 'gates'], ['submission', 'scoring']]);
    expect(moveTo(L, 'gates', 1, 1).columns).toEqual([['dates', 'buyer'], ['submission', 'gates', 'scoring']]);
  });
  it('drops it at the foot of a column', () => {
    expect(moveTo(L, 'dates', 1, 99).columns).toEqual([['gates', 'buyer'], ['submission', 'scoring', 'dates']]);
    expect(moveTo(L, 'dates', 0, 99).columns).toEqual([['gates', 'buyer', 'dates'], ['submission', 'scoring']]);
  });
  it('changes nothing when dropped where it is, or with an unknown key', () => {
    expect(moveTo(L, 'gates', 0, 1)).toBe(L);
    expect(moveTo(L, 'nope', 0, 0)).toBe(L);
  });
  it('steps up and down its column and stays at the ends', () => {
    expect(moveBy(L, 'gates', 'up').columns[0]).toEqual(['gates', 'dates', 'buyer']);
    expect(moveBy(L, 'gates', 'down').columns[0]).toEqual(['dates', 'buyer', 'gates']);
    expect(moveBy(L, 'dates', 'up')).toBe(L);
    expect(moveBy(L, 'scoring', 'down')).toBe(L);
  });
  it('steps across to the other column at the same height', () => {
    expect(moveBy(L, 'gates', 'right').columns).toEqual([['dates', 'buyer'], ['submission', 'gates', 'scoring']]);
    expect(moveBy(L, 'buyer', 'right').columns[1]).toEqual(['submission', 'scoring', 'buyer']);
    expect(moveBy(L, 'gates', 'left')).toBe(L);
  });
  it('finds a card', () => {
    expect([find(L, 'scoring'), find(L, 'contract')]).toEqual([{ col: 1, at: 1 }, null]);
  });
});

describe('hiding and showing', () => {
  it('hides a card and brings it back at the foot of the shorter column', () => {
    const h = hide(L, 'submission');
    expect(h.columns).toEqual([['dates', 'gates', 'buyer'], ['scoring']]);
    expect(h.hidden).toEqual(['contract', 'submission']);
    const s = show(h, 'contract');
    expect(s.columns[1]).toEqual(['scoring', 'contract']);
    expect(s.hidden).toEqual(['submission']);
  });
  it('ignores a card that is not there', () => {
    expect(hide(L, 'contract')).toBe(L);
    expect(show(L, 'gates')).toBe(L);
  });
});

it('names a card by its card title, else its own name', () => {
  const titles = new Map([['gates', 'Go/no-go gates']]);
  expect([cardTitle('gates', titles), cardTitle('dates', titles), cardTitle('x', titles)]).toEqual(['Go/no-go gates', 'Key dates', 'x']);
});

it('sends only the layout', () => {
  const extra = { ...L, saved: true } as Layout;
  expect(toBody(extra)).toEqual({ columns: L.columns, hidden: ['contract'] });
});

it('starts with Key dates and Submission at the top', () => {
  expect([DEFAULT_LAYOUT.columns[0][0], DEFAULT_LAYOUT.columns[1][0]]).toEqual(['dates', 'submission']);
});

describe('the reading order', () => {
  it('goes across the two columns row by row', () => {
    expect(readingOrder({ columns: [['a', 'b', 'c'], ['x', 'y']], hidden: [] })).toEqual(['a', 'x', 'b', 'y', 'c']);
    expect(readingOrder({ columns: [['a'], ['x', 'y', 'z']], hidden: [] })).toEqual(['a', 'x', 'y', 'z']);
  });
  it('skips hidden cards and copes with empty columns', () => {
    expect(readingOrder({ columns: [['a', 'b'], ['x']], hidden: ['x'] })).toEqual(['a', 'b']);
    expect(readingOrder({ columns: [[], []], hidden: [] })).toEqual([]);
  });
});

describe('hiding a card the assistant keeps shown', () => {
  it('leaves a locked card where it is and hides any other', () => {
    expect(hide(L, 'gates', ['gates', 'dates'])).toBe(L);
    expect(hide(L, 'buyer', ['gates', 'dates']).hidden).toEqual(['contract', 'buyer']);
  });
});

describe('whether Done changed anything', () => {
  it('is the same layout when nothing moved, and not when a card moved or hid', () => {
    expect(sameLayout(DEFAULT_LAYOUT, { columns: [[...DEFAULT_LAYOUT.columns[0]], [...DEFAULT_LAYOUT.columns[1]]], hidden: [...DEFAULT_LAYOUT.hidden] })).toBe(true);
    const key = DEFAULT_LAYOUT.columns[0][0];
    expect(sameLayout(DEFAULT_LAYOUT, moveBy(DEFAULT_LAYOUT, key, 'down'))).toBe(false);
    expect(sameLayout(DEFAULT_LAYOUT, hide(DEFAULT_LAYOUT, key))).toBe(false);
  });
});

describe('moving a card in the reading order', () => {
  // reads: dates, submission, gates, scoring, buyer
  it('swaps a card with the one before it, across the columns', () => {
    expect(readingOrder(moveInReading(L, 'submission', 'up'))).toEqual(['submission', 'dates', 'gates', 'scoring', 'buyer']);
    expect(moveInReading(L, 'submission', 'up').columns).toEqual([['submission', 'gates', 'buyer'], ['dates', 'scoring']]);
  });
  it('swaps a card with the one after it', () => {
    expect(readingOrder(moveInReading(L, 'gates', 'down'))).toEqual(['dates', 'submission', 'scoring', 'gates', 'buyer']);
  });
  it('moves down into the foot of the longer column', () => {
    expect(readingOrder(moveInReading(L, 'scoring', 'down'))).toEqual(['dates', 'submission', 'gates', 'buyer', 'scoring']);
  });
  it('changes nothing for the first card up, the last card down, or a card that is not shown', () => {
    expect(moveInReading(L, 'dates', 'up')).toBe(L);
    expect(moveInReading(L, 'buyer', 'down')).toBe(L);
    expect(moveInReading(L, 'contract', 'up')).toBe(L);
  });
  it('keeps the hidden cards where they were', () => {
    const m = moveInReading(L, 'gates', 'up');
    expect(m.hidden).toEqual(['contract']);
    expect(m.columns[0].length + m.columns[1].length).toBe(5);
  });
  it('moves among the drawn cards when some of the layout is not drawn', () => {
    expect(readingOrder(moveInReading(L, 'gates', 'down', ['dates', 'gates', 'buyer']))).toEqual(['dates', 'submission', 'buyer', 'scoring', 'gates']);
  });
  it('does not change the layout it was given', () => {
    const before = JSON.stringify(L);
    moveInReading(L, 'gates', 'down');
    expect(JSON.stringify(L)).toBe(before);
  });
});
