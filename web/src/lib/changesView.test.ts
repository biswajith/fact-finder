import { describe, expect, it } from 'vitest';
import type { Change } from '../api/types';
import { canUndo, correctionWords, detailsOf, docCounts, docOf, dueAction, fieldName, fieldValue, opLabel, whenMade, whoMade, wordDiff } from './changesView';

const change = (over: Partial<Change>): Change => ({ id: 'c1', op: 'edit', at: '', source: '', reason: '', fields: {}, undone: false, undoable: true, ...over });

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

  it('reads the details a change record carries beyond its plain fields, and defaults what it leaves out', () => {
    expect(detailsOf(change({ before: { text: 'old' }, conflict_title: 'Two dates', choice: 'Page 3', description: 'Set a to b' })))
      .toEqual({ before: { text: 'old' }, conflictTitle: 'Two dates', choice: 'Page 3', description: 'Set a to b', page: '', undoneBy: '', undoneAt: '', effects: [], valueName: '' });
    expect(detailsOf(change({}))).toEqual({ before: {}, conflictTitle: '', choice: '', description: '', page: '', undoneBy: '', undoneAt: '', effects: [], valueName: '' });
    expect(detailsOf(change({ fact_page: '8', undone_source: 'chat', undone_at: '2026-11-25T14:51:48Z' })))
      .toMatchObject({ page: '8', undoneBy: 'The chat', undoneAt: '2026-11-25T14:51:48Z' });
    expect(detailsOf(change({ effects: ['Deleted \u201cx\u201d'] })).effects).toEqual(['Deleted \u201cx\u201d']);
    expect(detailsOf(change({ value_name: 'Contract: Term' })).valueName).toBe('Contract: Term');
  });

  it('gives a time as day, month and clock, and nothing for a bad one', () => {
    expect(whenMade('not a date')).toBe('');
    expect(whenMade('2026-11-25T14:51:48Z')).toMatch(/25 Nov/);
  });
});

describe('a document row', () => {
  it('is worded by the document, and cannot be undone', () => {
    expect(opLabel('document', { label: 'Addendum 1' })).toBe('Read Addendum 1');
    expect(whoMade('document', { label: 'Addendum 1' })).toBe('Addendum 1');
    expect(canUndo({ undone: false, op: 'document' })).toBe(false);
  });

  it('counts only the parts that are not zero', () => {
    expect(docCounts({ stale: 12, added: 3, settled: [{ id: 'a', title: 'x' }] })).toBe('12 facts partly replaced \u00b7 3 added \u00b7 1 conflict settled');
    expect(docCounts({ stale: 1, added: 0, settled: [] })).toBe('1 fact partly replaced');
    expect(docCounts({ stale: 0, added: 0, settled: [] })).toBe('');
  });

  it('reads the fields, dropping what is not the right shape', () => {
    const d = docOf({ values: [{ key: 'k', name: 'N', before: 'a', after: '', fact_id: 'f1' }], kept: [{ key: 'q', name: 'Q', value: 'v', fact_id: 'f2' }, 7], label: 'Addendum 1', raised: [{ id: 'd:1', title: 'T', said: ['x', '', 3] }], stale: 'no' });
    expect(d.values[0]).toMatchObject({ name: 'N', after: '' });
    expect(d.kept).toEqual([{ key: 'q', name: 'Q', value: 'v', fact_id: 'f2' }]);
    expect(d.label).toBe('Addendum 1');
    expect(d.raised[0].said).toEqual(['x']);
    expect(d.stale).toBe(0);
    expect(docOf({}).replaced).toEqual([]);
    expect(docOf({}).kept).toEqual([]);
  });

  it('lists the team corrections the document met, and says where each stands', () => {
    const d = docOf({ corrections: [{ conflict_id: 'd:1', title: 'Addendum 1 gives award date as 22 Jan; the bid team set 2 Jan', key: 'award.date', ours: '2 Jan', theirs: '22 Jan', status: 'kept' }, 'x'] });
    expect(d.corrections).toEqual([{ conflict_id: 'd:1', title: 'Addendum 1 gives award date as 22 Jan; the bid team set 2 Jan', key: 'award.date', fact_id: '', ours: '2 Jan', theirs: '22 Jan', status: 'kept' }]);
    expect(docOf({}).corrections).toEqual([]);
    expect(correctionWords('applied')).toBe("The documents' value applies");
    expect(correctionWords('asked')).toBe('Waiting for your choice');
    expect(correctionWords('kept')).toBe('Kept yours');
    expect(correctionWords('asked the buyer')).toBe('Asked the buyer');
  });
});

describe('a team correction against a document', () => {
  it('words the retire, and the choice a document made itself by its name', () => {
    expect(opLabel('retire')).toBe('Retired a team value');
    expect(opLabel('resolve', { option: 0, label: 'Addendum 1' }, 'document')).toBe("Addendum 1 applied (uploaded after the bid team's change)");
    expect(opLabel('resolve', { option: 0 }, 'ui')).toBe('Resolved a conflict');
    expect(whoMade('document', { label: 'Addendum 1' })).toBe('Addendum 1');
  });
});

describe('an Overview change', () => {
  it('is worded as a change to the Overview, and can be undone while it stands', () => {
    expect(opLabel('overview', {}, 'chat')).toBe('Changed the Overview');
    expect(canUndo({ undone: false, op: 'overview' })).toBe(true);
    expect(canUndo({ undone: true, op: 'overview' })).toBe(false);
  });
  it('takes its words from the description the server wrote', () => {
    expect(detailsOf(change({ description: "Overview: card 'Insurance levels' added" })).description).toBe("Overview: card 'Insurance levels' added");
  });
});

describe('the due date row', () => {
  const fields = { title: 'Due date: typed 2027-04-01 \u2192 document 2027-03-03 (uploaded 2026-12-02)', action: 'Keep the typed date' };
  it('reads as its title, has its own button and no Undo', () => {
    expect(opLabel('due', fields)).toBe(fields.title);
    expect(dueAction({ op: 'due', fields })).toBe('Keep the typed date');
    expect(dueAction({ op: 'edit', fields })).toBe('');
    expect(canUndo({ undone: false, op: 'due' })).toBe(false);
  });
});
