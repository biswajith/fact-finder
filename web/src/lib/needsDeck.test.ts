import { describe, expect, it } from 'vitest';
import type { OutlineItem } from '../api/types';
import { aboutText, conflictLines, itemLines, needItems, placeText, putBackText } from './needsDeck';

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
