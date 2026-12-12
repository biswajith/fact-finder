import { describe, expect, it } from 'vitest';
import { conflictLine, conflictLink, countsLine, kindWord, optionOf, partNotes, questionAbout } from './outlineView';

const part = { key: 'k', title: 'Pricing', kind: 'section', proposed: false, returned_as: [] as string[], items: 4, mentioned: 0, criteria: 0,
  budget: '', due: '', owner: '', reviewer: '', status: 'Not started' as const };

describe('partNotes', () => {
  it('says only the item count for a plain section the buyer prescribed', () => {
    expect(partNotes(part)).toEqual(['4 items']);
    expect(kindWord(part)).toBe('');
  });
  it('adds the kind, proposed and the file the part is returned as, in that order', () => {
    expect(partNotes({ ...part, kind: 'attachment', proposed: true, returned_as: ['pricing.xlsx'], items: 1 })).toEqual(['attachment', 'proposed', 'returned as pricing.xlsx', '1 item']);
  });
  it('says how many items are only mentioned in the part, after the items answered in full, and nothing for none', () => {
    expect(partNotes({ ...part, mentioned: 2, criteria: 3 })).toEqual(['4 items', '2 mentioned']);
    expect(partNotes({ ...part, criteria: 3 })).toEqual(['4 items']);
  });
  it('ends with the number of sub-sections when the part is split', () => {
    expect(partNotes({ ...part, mentioned: 2 }, 3)).toEqual(['4 items', '2 mentioned', '3 sub-sections']);
    expect(partNotes(part, 1)).toEqual(['4 items', '1 sub-section']);
    expect(partNotes(part, 0)).toEqual(['4 items']);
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
