import { describe, expect, it } from 'vitest';
import { countsLine, kindWord, partNotes } from './outlineView';

const part = { key: 'k', title: 'Pricing', kind: 'section', proposed: false, returned_as: [] as string[], items: 4 };

describe('partNotes', () => {
  it('says only the item count for a plain section the buyer prescribed', () => {
    expect(partNotes(part)).toEqual(['4 items']);
    expect(kindWord(part)).toBe('');
  });
  it('adds the kind, proposed and the file the part is returned as, in that order', () => {
    expect(partNotes({ ...part, kind: 'attachment', proposed: true, returned_as: ['pricing.xlsx'], items: 1 })).toEqual(['attachment', 'proposed', 'returned as pricing.xlsx', '1 item']);
  });
});

describe('countsLine', () => {
  it('leaves out a zero count other than the items', () => {
    expect(countsLine({ items: 142, left_out: 3, sending: 0, not_placed: 0 })).toBe('142 items · 3 left out');
    expect(countsLine({ items: 0, left_out: 0, sending: 0, not_placed: 2 })).toBe('0 items · 2 not placed');
    expect(countsLine({ items: 1, left_out: 0, sending: 0, not_placed: 0 })).toBe('1 item');
  });
  it('shows the items about sending between the left out and the not placed', () => {
    expect(countsLine({ items: 12, left_out: 3, sending: 5, not_placed: 1 })).toBe('12 items · 3 left out · 5 for sending · 1 not placed');
    expect(countsLine({ items: 9, left_out: 0, sending: 1, not_placed: 0 })).toBe('9 items · 1 for sending');
  });
});
