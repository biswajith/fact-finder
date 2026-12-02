import { describe, expect, it } from 'vitest';
import { canUndo, detailsOf, fieldName, fieldValue, opLabel, whenMade, whoMade, wordDiff } from './changesView';

describe('wordDiff', () => {
  it('marks only the words that changed', () => {
    const d = wordDiff('Proposals are due May 24, 2024 at 2:00 pm ET.', 'Proposals are due May 31, 2024 at 2:00 pm ET.');
    expect(d).toEqual([
      { text: 'Proposals are due May ', kind: 'same' },
      { text: '24, ', kind: 'del' },
      { text: '31, ', kind: 'ins' },
      { text: '2024 at 2:00 pm ET.', kind: 'same' },
    ]);
  });

  it('rebuilds both sides from its parts', () => {
    const a = 'The vendor must host the system.';
    const b = 'The vendor may host the system in the cloud.';
    const d = wordDiff(a, b);
    expect(d.filter((p) => p.kind !== 'ins').map((p) => p.text).join('')).toBe(a);
    expect(d.filter((p) => p.kind !== 'del').map((p) => p.text).join('')).toBe(b);
  });

  it('handles empty sides', () => {
    expect(wordDiff('', 'New text')).toEqual([{ text: 'New text', kind: 'ins' }]);
    expect(wordDiff('Old', '')).toEqual([{ text: 'Old', kind: 'del' }]);
  });
});

describe('fields in words', () => {
  it('names categories and fields', () => {
    expect(fieldValue('category', 'B')).toBe('Buyer information');
    expect(fieldValue('flags', [])).toBe('none');
    expect(fieldName('citation_ids')).toBe('Citations');
  });
});

describe('what a change shows', () => {
  it('words the operation and who made it', () => {
    expect(opLabel('set_value')).toBe('Set a value');
    expect(opLabel('mystery')).toBe('mystery');
    expect(whoMade('chat')).toBe('The chat');
    expect(whoMade('ui')).toBe('You');
  });

  it('lets a standing change be undone, and not one already undone or an undo', () => {
    expect(canUndo({ undone: false, op: 'edit' })).toBe(true);
    expect(canUndo({ undone: true, op: 'edit' })).toBe(false);
    expect(canUndo({ undone: false, op: 'undo' })).toBe(false);
  });

  it('reads the details a change record carries beyond its named fields', () => {
    expect(detailsOf({ before: { text: 'old' }, conflict_title: 'Two dates', choice: 'Page 3', description: 'Set a to b' }))
      .toEqual({ before: { text: 'old' }, conflictTitle: 'Two dates', choice: 'Page 3', description: 'Set a to b', page: '', undoneBy: '', undoneAt: '', effects: [], valueName: '' });
    expect(detailsOf({ before: 'x' })).toEqual({ before: {}, conflictTitle: '', choice: '', description: '', page: '', undoneBy: '', undoneAt: '', effects: [], valueName: '' });
    expect(detailsOf({ fact_page: '8', undone_source: 'chat', undone_at: '2026-11-25T14:51:48Z' }))
      .toMatchObject({ page: '8', undoneBy: 'The chat', undoneAt: '2026-11-25T14:51:48Z' });
    expect(detailsOf({ effects: ['Deleted \u201cx\u201d', 3] }).effects).toEqual(['Deleted \u201cx\u201d']);
    expect(detailsOf({ value_name: 'Contract: Term' }).valueName).toBe('Contract: Term');
  });

  it('gives a time as day, month and clock, and nothing for a bad one', () => {
    expect(whenMade('not a date')).toBe('');
    expect(whenMade('2026-11-25T14:51:48Z')).toMatch(/25 Nov/);
  });
});
