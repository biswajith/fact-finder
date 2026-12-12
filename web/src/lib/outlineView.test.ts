import { describe, expect, it } from 'vitest';
import { cardCounts, conflictLine, conflictLink, countsLine, optionOf, questionAbout } from './outlineView';

const part = (over: Record<string, unknown> = {}) => ({ items: 4, owner: '', ...over });

describe('cardCounts', () => {
  const counts = { items: 12, left_out: 0, sending: 0, not_placed: 0, whole: 0 };
  it('counts the requirements placed in sections and the sections owned, and leaves out a zero count', () => {
    expect(cardCounts({ counts, parts: [part({ owner: 'Ana' }), part({ items: 1 })] })).toBe('5 requirements placed in sections · 1/2 sections owned');
    expect(cardCounts({ counts, parts: [part({ items: 1 })] })).toBe('1 requirement placed in sections · 0/1 sections owned');
  });
  it('says what is for the whole response, for sending, left out and not placed, in that order', () => {
    expect(cardCounts({ counts: { items: 20, whole: 3, sending: 2, left_out: 4, not_placed: 1 }, parts: [part()] })).toBe(
      '4 requirements placed in sections · 3 for the whole response · 2 packaging and sending · 4 left out · 1 not placed · 0/1 sections owned');
  });
});

describe('countsLine', () => {
  it('leaves out a zero count other than the items', () => {
    expect(countsLine({ items: 142, left_out: 3, sending: 0, not_placed: 0, whole: 0 })).toBe('142 items · 3 left out');
    expect(countsLine({ items: 0, left_out: 0, sending: 0, not_placed: 2, whole: 0 })).toBe('0 items · 2 not placed');
    expect(countsLine({ items: 1, left_out: 0, sending: 0, not_placed: 0, whole: 0 })).toBe('1 item');
  });
  it('shows the items about sending between the left out and the not placed', () => {
    expect(countsLine({ items: 12, left_out: 3, sending: 5, not_placed: 1, whole: 0 })).toBe('12 items · 3 left out · 5 for sending · 1 not placed');
    expect(countsLine({ items: 9, left_out: 0, sending: 1, not_placed: 0, whole: 0 })).toBe('9 items · 1 for sending');
  });
});

const question = { finding: 'f1', question: 'Where does the management plan go?', found: 'Two sections claim it.', buyer_words: ['in Section 4', 'in Form P'], why_open: 'Both are required.', options: [] };

describe('questionAbout', () => {
  it('gives what was found, the buyer\'s words each quoted, and why it is open, in that order', () => {
    expect(questionAbout(question)).toEqual([
      { label: 'What was found', text: 'Two sections claim it.' },
      { label: "The buyer's words", text: '"in Section 4"; "in Form P"' },
      { label: 'Why it is open', text: 'Both are required.' },
    ]);
  });
  it('leaves out an empty line, so a question of an old outline has none', () => {
    expect(questionAbout({ ...question, found: '', buyer_words: [], why_open: '' })).toEqual([]);
    expect(questionAbout({ ...question, buyer_words: [] }).map((l) => l.label)).toEqual(['What was found', 'Why it is open']);
  });
});

describe('optionOf', () => {
  it('gives an option that changes the outline what it will do as its detail', () => {
    expect(optionOf({ key: '1', label: 'Merge them', changes: true, did: 'Merged S2 into S3' })).toEqual({ id: '1', label: 'Merge them', detail: 'Merged S2 into S3' });
  });
  it('gives an option that leaves the outline as it is no detail', () => {
    expect(optionOf({ key: '2', label: 'Keep them apart', changes: false, did: '' })).toEqual({ id: '2', label: 'Keep them apart' });
  });
});

describe('conflictLine', () => {
  const parts = [{ ...part, key: 'S1', title: 'Approach' }, { ...part, key: 'S3', title: 'Price form' }];
  const conflict = { id: 'k_1', title: 'Two reporting intervals', internal: false, labels: ['R1', 'R2'], parts: ['S1', 'S3'] };
  it('names the items, the parts by title and the conflict', () => {
    expect(conflictLine(conflict, parts)).toBe('R1, R2 in Approach, Price form: Two reporting intervals');
  });
  it('never shows the title of a conflict from our own records', () => {
    expect(conflictLine({ ...conflict, internal: true }, parts)).toBe('R1, R2 in Approach, Price form: in an open conflict');
  });
  it('names a place that is not a part of the outline by its key', () => {
    expect(conflictLine({ ...conflict, parts: ['whole'] }, parts)).toBe('R1, R2 in whole: Two reporting intervals');
  });
  it('links to the Conflicts page opened on the conflict', () => {
    expect(conflictLink('b1', 'k_1')).toBe('/bids/b1/conflicts?id=k_1');
  });
});
