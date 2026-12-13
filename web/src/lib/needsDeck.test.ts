import { describe, expect, it } from 'vitest';
import type { Conflict, OutlineItem } from '../api/types';
import { aboutText, conflictChoices, conflictLines, itemLines, needItems, placeText, putBackText, saysShort } from './needsDeck';

const item = (label: string, text = 't', reason = ''): OutlineItem => ({ label, text, reason } as OutlineItem);
const o = {
  questions: [{ finding: 'f1' }] as never[],
  conflicts: [{ id: 'c1', title: 'T', labels: ['R1'], parts: ['p2', 'zz'], internal: false }] as never[],
  left_out: [item('R9', 'cancel', 'not a requirement')],
  not_placed: [item('R11')],
};

describe('needItems', () => {
  it('lists asked-while-drafting, questions, conflicts, left out, not placed, each with its own id', () => {
    expect(needItems(o, [{ id: 'F2', text: 'x' }]).map((n) => n.id)).toEqual(['asked:F2', 'question:f1', 'conflict:c1', 'left:R9', 'notplaced:R11']);
  });
  it('is empty when nothing is open', () => expect(needItems({ questions: [], conflicts: [], left_out: [], not_placed: [] })).toEqual([]));
});

describe('card lines and messages', () => {
  it('names the sections a conflict touches as the nav numbers them, and a place with no section by its key', () => {
    const lines = conflictLines(o.conflicts[0], [{ key: 'p1', title: 'One.' }, { key: 'p2', title: 'Two:' }]);
    expect(lines[1]).toEqual({ label: 'Touches', text: '2. Two, zz' });
    expect(lines[0].label).toBe('Conflict');
  });
  it('gives the text and the reason of an item, leaving out a reason it has not', () => {
    expect(itemLines(item('R9', 'cancel', 'why'))).toEqual([{ label: 'Text', text: 'cancel' }, { label: 'Why', text: 'why' }]);
    expect(itemLines(item('R9', 'cancel'))).toEqual([{ label: 'Text', text: 'cancel' }]);
  });
  it('writes the messages the change box starts with', () => {
    expect(putBackText('R9')).toBe('Put R9 back in the outline: ');
    expect(placeText('R11', '2. Form B Pricing')).toBe('Place R11 in section 2. Form B Pricing: ');
    expect(aboutText('R9', 'hello')).toBe('About R9: hello');
  });
});

describe('conflict options', () => {
  const side = (label: string, text: string, effect = 'Closes the conflict.', cited = true) =>
    ({ label, text, effect, changes: [], question: false, citation: cited && text ? { id: 'p1.1', page: 4, page_label: '4', section: label } : null });
  const conflict = (options: unknown[], status = 'open') => ({ status, options } as unknown as Conflict);

  it('names two sides on the same page and heading by their own words, with the place and effect under them', () => {
    const got = conflictChoices(conflict([side('Page 4: 2.1 Forms', 'The form is Attachment A.'), side('Page 4: 2.1 Forms', 'The form is Attachment B.')]));
    expect(got.map((x) => x.label)).toEqual(['The form is Attachment A.', 'The form is Attachment B.']);
    expect(got[0].detail).toBe('Page 4: 2.1 Forms · Closes the conflict.');
  });

  it('keeps the name of an answer named by what it does, such as keeping our value', () => {
    const got = conflictChoices(conflict([side('Keep ours', '2027-03-15', 'Closes the conflict.', false)]));
    expect(got).toEqual([{ id: '0', label: 'Keep ours', detail: 'Closes the conflict.' }]);
  });

  it('keeps the label of an answer with no words of its own, such as asking the buyer', () => {
    const got = conflictChoices(conflict([side('Ask the buyer', '', 'Changes nothing.')]));
    expect(got).toEqual([{ id: '0', label: 'Ask the buyer', detail: 'Changes nothing.' }]);
  });

  it('offers nothing for a settled conflict or one not at hand', () => {
    expect(conflictChoices(conflict([side('a', 'b')], 'resolved'))).toEqual([]);
    expect(conflictChoices(undefined)).toEqual([]);
  });

  it('cuts long words at a word, on one line, with an ellipsis', () => {
    const long = `${'word '.repeat(60)}end`;
    const got = saysShort(long);
    expect(got.length).toBeLessThanOrEqual(161);
    expect(got.endsWith('word…')).toBe(true);
    expect(saysShort('two\n lines')).toBe('two lines');
  });
});
