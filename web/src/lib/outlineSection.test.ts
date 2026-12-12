import { describe, expect, it } from 'vitest';
import type { OutlineItem } from '../api/types';
import { checkedOf, headingGroups, isChecklist } from './outlineSection';

const item = (label: string, heading: string, list: OutlineItem['list'] = 'requirement'): OutlineItem => ({
  label, list, text: label, same_as: '', main: 'S1', places: ['S1'], status: '', reason: '', heading, say: '', nothing_to_write: false, conflicts: [], fact_ids: [],
});
const sec = { key: 'S1', kind: 'section', limit: '', proposed: false, items: [item('R1', '4.1 Scope')], criteria: [item('C1', '', 'criterion')] };

describe('isChecklist', () => {
  it('is a form or attachment no criterion scores', () => {
    expect(isChecklist({ kind: 'form', criteria: [] })).toBe(true);
    expect(isChecklist({ kind: 'attachment', criteria: [] })).toBe(true);
    expect(isChecklist({ kind: 'form', criteria: [item('C1', '', 'criterion')] })).toBe(false);
    expect(isChecklist({ kind: 'section', criteria: [] })).toBe(false);
  });
});

describe('headingGroups', () => {
  it('groups under the buyer\'s heading in its order, pass/fail first, and keeps the ones with none apart', () => {
    const got = headingGroups([item('R3', '4.10 Later'), item('R2', '4.2 Objective'), item('G1', '4.2 Objective', 'gate'), item('R5', '')]);
    expect(got.map((g) => [g.heading, g.reqs.map((r) => r.item.label)])).toEqual([['4.2 Objective', ['G1', 'R2']], ['4.10 Later', ['R3']], ['No heading given', ['R5']]]);
  });
});

describe('checkedOf', () => {
  it('says what no criterion scores, a page limit not given, a section the outline added and nothing asked', () => {
    expect(checkedOf({ ...sec, criteria: [], proposed: true, items: [] }, []).map((c) => c.text)).toEqual([
      'No criterion scores this section on its own.', 'The buyer gives no page limit for it.', "The outline added this section: the buyer's format does not name it.", 'Nothing is asked of it directly.',
    ]);
  });
  it('says nothing for a section that is scored, has a limit, is the buyer\'s and has requirements', () => {
    expect(checkedOf({ ...sec, limit: '20 pages' }, [])).toEqual([]);
  });
  it('does not say a checklist is unscored, and names its open conflicts with their IDs', () => {
    const got = checkedOf({ ...sec, kind: 'form', criteria: [], limit: '2 pages' }, [{ id: 'k1', parts: ['S1'], title: 'Two intervals', internal: false }, { id: 'k2', parts: ['S2'], title: 'x', internal: false }]);
    expect(got).toEqual([{ text: 'An open conflict touches its requirements: Two intervals', conflictId: 'k1' }]);
  });
});
