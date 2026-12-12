import { describe, expect, it } from 'vitest';
import { addEdits, flushBodies, hasEdits, withEdits } from './outlineEdits';
import { emptyPage, liveFromStored, type LivePart, type LiveState } from './outlineLive';

const part = (key: string, over: Partial<LivePart> = {}): LivePart => ({
  key, title: key, kind: 'section', proposed: false, limit: '', group: '', purpose: '', buyer_words: '', returned_as: [], tables: [], items: [], also: [], criteria: [],
  plan: null, plan_faults: [], guidance: [], budget: '', due: '', owner: '', owner_is_reviewer: false, reviewer: '', status: 'Not started', state: 'waiting', ...over,
});
const o: LiveState = { ...liveFromStored({ ...emptyPage(), id: 'o_1' }), parts: [part('S1'), part('S2', { reviewer: 'Sam' })], owners: { whole: 'Jo', sending: '' } };

describe('fields typed during a run', () => {
  it('keeps what was typed by section, the last value of a field winning', () => {
    const e = addEdits(addEdits({}, ['S1', 'S2'], { owner: 'Ana' }), ['S1'], { owner: 'Bo', budget: '8' });
    expect(e).toEqual({ S1: { owner: 'Bo', budget: '8' }, S2: { owner: 'Ana' } });
    expect(hasEdits({})).toBe(false);
    expect(hasEdits(e)).toBe(true);
  });
  it('draws the values on the sections as they will be, flags an owner who reviews their own, and leaves the page as it was with none', () => {
    const e = addEdits({}, ['S2'], { owner: 'Sam' });
    const drawn = withEdits(o, e);
    expect(drawn.parts.map((p) => [p.owner, p.owner_is_reviewer])).toEqual([['', false], ['Sam', true]]);
    expect(o.parts[1].owner).toBe('');
    expect(withEdits(o, {})).toBe(o);
    expect(withEdits(o, addEdits({}, ['whole'], { owner: 'Kim' })).owners).toEqual({ whole: 'Kim', sending: '' });
  });
  it('sends one call per field and value over the sections the stored outline has, and drops the others', () => {
    const e = addEdits(addEdits(addEdits({}, ['S1', 'S2', 'S7'], { owner: 'Ana' }), ['S2'], { status: 'Writing' }), ['sending'], { owner: 'Ana' });
    expect(flushBodies(e, ['S1', 'S2'])).toEqual([{ parts: ['S1', 'S2', 'sending'], set: { owner: 'Ana' } }, { parts: ['S2'], set: { status: 'Writing' } }]);
    expect(flushBodies({}, ['S1'])).toEqual([]);
  });
});
