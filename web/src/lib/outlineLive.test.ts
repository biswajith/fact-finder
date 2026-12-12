import { describe, expect, it } from 'vitest';
import type { OutlineItem, OutlinePage, OutlinePagePart, OutlinePlan } from '../api/types';
import { applyBuild, emptyDraft, type BuildItem, type BuildPart, type OutlineDraft } from './outlineBuild';
import { countChanges, emptyPage, liveFrom, liveFromStored, notesOf, runFacts, withFlash, withPartLinks, type RunFacts } from './outlineLive';
import { outlineProgress } from './outlineProgress';

const item = (label: string, over: Partial<OutlineItem> = {}): OutlineItem =>
  ({ label, text: `${label} words`, list: 'requirement', main: '', places: [], status: '', reason: '', say: '', heading: '', same_as: '', conflicts: [], fact_ids: [`f_${label}`], nothing_to_write: false, ...over });
const part = (key: string, over: Partial<OutlinePagePart> = {}): OutlinePagePart => ({
  key, title: key, kind: 'section', proposed: false, limit: '', group: '', purpose: '', buyer_words: '', returned_as: [], tables: [], items: [], also: [],
  criteria: [], plan: null, plan_faults: [], guidance: [],
  budget: '', due: '', owner: '', owner_is_reviewer: false, reviewer: '', status: 'Not started', ...over,
});
const plan: OutlinePlan = { what_it_is: 'The prices', must_show: [], risks: [], split: { decision: '', reason: '', at_part_level: [], subsections: [] } };
const stored = (parts: OutlinePagePart[], over: Partial<OutlinePage> = {}): OutlinePage => ({ ...emptyPage(), id: 'o_1', parts, ...over });

const bpart = (key: string, over: Partial<BuildPart> = {}): BuildPart => ({ key, title: key, group: '', added: false, purpose: '', ...over });
const bitem = (label: string, main: string, over: Partial<BuildItem> = {}): BuildItem => ({ label, text: `${label} words`, list: 'requirement', main, also: [], where: main ? 'part' : 'not_placed', ...over });
type Ev = { kind: string } & Record<string, unknown>;
const draftOf = (...events: Ev[]): OutlineDraft => events.reduce(applyBuild, emptyDraft());
const parts = (...ps: BuildPart[]) => ({ kind: 'parts', parts: ps });
const items = (...xs: BuildItem[]) => ({ kind: 'items', items: xs });
const finding = (state: string, did: string[], ps: string[] = ['S1'], id = 'F1') => ({ kind: 'finding', id, text: 'R2 is in the wrong part', state, did, parts: ps });

const FULL = (phase: RunFacts['phase']): RunFacts => ({ full: true, phase });
const CHANGE: RunFacts = { full: false, phase: '' };
const states = (o: { parts: { key: string; state: string }[] }) => o.parts.map((p) => [p.key, p.state]);

describe('liveFromStored', () => {
  const s = stored([part('S1'), part('S2')]);
  it('makes every part ready, with no flash and no note', () => {
    expect(liveFromStored(s).parts.map((p) => [p.key, p.state, p.flash, p.note])).toEqual([['S1', 'ready', undefined, undefined], ['S2', 'ready', undefined, undefined]]);
  });
  it('keeps the rest of the stored page and the parts\' own data, and leaves the stored page as it was', () => {
    const live = liveFromStored(s);
    expect(live.id).toBe('o_1');
    expect(live.parts[0]).toMatchObject(part('S1'));
    expect(s.parts[0]).not.toHaveProperty('state');
  });
  it('puts a note on each part a fixed finding of the stored check names, with what was done', () => {
    const repair = { moved_items: 1, parts_before: 3, parts_after: 3, findings: [
      { id: 'F1', text: 'wrong part', state: 'fixed', did: ['Moved R2 to Pricing'], parts: ['S2', 'S1'] },
      { id: 'F2', text: 'asks', state: 'question', did: [], parts: ['S2'] },
    ] };
    const live = liveFromStored({ ...s, repair });
    expect(live.parts.map((p) => p.note)).toEqual(['Fixed while drafting: Moved R2 to Pricing', 'Fixed while drafting: Moved R2 to Pricing']);
    expect(notesOf([{ state: 'left', did: ['x'], parts: ['S1'] }])).toEqual({});
  });
  it('copes with a stored page that has no repair record', () => {
    expect(() => liveFromStored({ ...s, repair: undefined } as unknown as OutlinePage)).not.toThrow();
  });
});

describe('liveFrom, a full make', () => {
  const stage = (phase: RunFacts['phase'], ...events: Ev[]) => liveFrom(null, draftOf(...events), FULL(phase));

  it('shows none of the outline being replaced until the run names its parts, and a change in words shows the stored one', () => {
    const s = stored([part('S1', { items: [item('R1', { main: 'S1' })] })], { whole: [item('R7')], counts: { items: 1, left_out: 0, not_placed: 0, sending: 0, whole: 1 } });
    const read = draftOf({ kind: 'read', counts: { requirements: 1, gates: 0, criteria: 0, rules: 0 } });
    const o = liveFrom(s, read, FULL('read'));
    expect([o.parts, o.whole, o.counts.items, o.id]).toEqual([[], [], 0, 'o_1']);
    expect(liveFrom(s, null, FULL('read')).parts).toEqual([]);
    expect(states(liveFrom(s, read, CHANGE))).toEqual([['S1', 'ready']]);
    expect(liveFrom(null, null).parts).toEqual([]);
  });

  it('keeps the planning fields of the stored section of the same title, and none for a section whose title is new', () => {
    const s = stored([part('A', { title: 'Technical', owner: 'Jordan', reviewer: 'Sam', budget: '12', due: '2027-03-01', status: 'Writing' }), part('B', { title: 'Pricing', owner: 'Lee' })]);
    const o = liveFrom(s, draftOf(parts(bpart('S1', { title: 'Pricing' }), bpart('S2', { title: 'Technical' }), bpart('S3', { title: 'Case studies' }))), FULL('find'));
    expect(o.parts.map((p) => [p.title, p.owner, p.reviewer, p.budget, p.due, p.status])).toEqual([
      ['Pricing', 'Lee', '', '', '', 'Not started'], ['Technical', 'Jordan', 'Sam', '12', '2027-03-01', 'Writing'], ['Case studies', '', '', '', '', 'Not started'],
    ]);
  });

  it('puts a part that has nothing placed yet as waiting, one with items arriving as placing, and the rest waiting', () => {
    const o = stage('place', parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1')));
    expect(states(o)).toEqual([['S1', 'placing'], ['S2', 'waiting']]);
    expect(o.parts[0].items.map((i) => i.label)).toEqual(['R1']);
  });

  it('has parts waiting while it finds them (step 2) and no plan on any', () => {
    const o = stage('find', parts(bpart('S1'), bpart('S2')));
    expect(states(o)).toEqual([['S1', 'waiting'], ['S2', 'waiting']]);
    expect(o.parts.map((p) => p.plan)).toEqual([null, null]);
  });

  it('says every part is ready when the run puts the outline together', () => {
    expect(states(stage('finish', parts(bpart('S1'))))).toEqual([['S1', 'ready']]);
  });

  it('merges the draft with the stored outline: the draft\'s parts and order, the stored data for a part it has, the stored items\' facts', () => {
    const s = stored([part('S2', { buyer_words: 'the buyer said', kind: 'form', plan, items: [item('R2', { main: 'S2' })] }), part('S9', { title: 'Gone' })]);
    const o = liveFrom(s, draftOf(parts(bpart('S1'), bpart('S2')), items(bitem('R2', 'S2'))), FULL('place'));
    expect(o.parts.map((p) => p.key)).toEqual(['S1', 'S2']);
    expect(o.parts[1]).toMatchObject({ buyer_words: 'the buyer said', kind: 'form', title: 'S2' });
    expect(o.parts[1].items[0].fact_ids).toEqual(['f_R2']);
    expect(o.parts[1].plan).toBeNull(); // the old plan is not shown for a part being made again
    expect(o.id).toBe('o_1');
  });

  it('names the volumes of the draft, with their parts, and the lists outside the parts', () => {
    const o = stage('place', parts(bpart('S1', { group: 'Volume 1' }), bpart('S2', { group: 'Volume 1' }), bpart('S3')),
      items(bitem('R1', 'S1'), bitem('R7', '', { where: 'whole' }), bitem('R9', '', { where: 'left_out' }), bitem('R3', 'S9')));
    expect(o.groups.map((g) => [g.title, g.parts])).toEqual([['Volume 1', ['S1', 'S2']]]);
    expect(o.parts.map((p) => p.group)).toEqual([o.groups[0].key, o.groups[0].key, '']);
    expect(o.whole.map((i) => i.label)).toEqual(['R7']);
    expect(o.left_out.map((i) => i.label)).toEqual(['R9']);
    expect(o.not_placed.map((i) => i.label)).toEqual(['R3']);
    expect(o.counts.items).toBe(4);
  });

  it('marks a part named by an open finding as being fixed, with the finding\'s words, and drops the mark when it is fixed', () => {
    const open = stage('check', parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1')), finding('open', []));
    expect(open.parts.map((p) => p.fixing)).toEqual(['R2 is in the wrong part', undefined]);
    const fixed = stage('check', parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1')), finding('open', []), finding('fixed', ['Moved R2']));
    expect(fixed.parts.map((p) => [p.fixing, p.note])).toEqual([[undefined, 'Fixed while drafting: Moved R2'], [undefined, undefined]]);
  });

  it('asks the stored questions of the outline being replaced no more', () => {
    const q = { question: 'q' } as unknown as OutlinePage['questions'][number];
    expect(liveFrom(stored([part('S1')], { questions: [q] }), draftOf(parts(bpart('S1'))), FULL('place')).questions).toEqual([]);
  });
});

describe('liveFrom, a change in words', () => {
  const s = stored([part('S1', { items: [item('R1', { main: 'S1' })] }), part('S2', { plan, items: [item('R2', { main: 'S2' })] }), part('S3', { plan })]);
  const opening = [parts(bpart('S1'), bpart('S2'), bpart('S3')), items(bitem('R1', 'S1'), bitem('R2', 'S2'))];

  it('keeps every part ready and readable, with its plan, when nothing changed yet', () => {
    const o = liveFrom(s, draftOf(...opening), CHANGE);
    expect(states(o)).toEqual([['S1', 'ready'], ['S2', 'ready'], ['S3', 'ready']]);
    expect(o.parts[1].plan).toEqual(plan);
  });

  it('puts only the parts whose items changed through placing', () => {
    const moved = [...opening, items(bitem('R1', 'S3'))];
    const o = liveFrom(s, draftOf(...moved), CHANGE);
    expect(states(o)).toEqual([['S1', 'placing'], ['S2', 'ready'], ['S3', 'placing']]);
    expect(o.parts[1].plan).toEqual(plan);
  });

  it('puts a part named by an open finding as being fixed, and a part the change adds through the states', () => {
    const o = liveFrom(s, draftOf(...opening, finding('open', ['Moved'], ['S2'])), CHANGE);
    expect(o.parts.map((p) => [p.key, p.state, p.fixing])).toEqual([['S1', 'ready', undefined], ['S2', 'placing', 'R2 is in the wrong part'], ['S3', 'ready', undefined]]);
    expect(states(liveFrom(s, draftOf(parts(bpart('S1'), bpart('S2'), bpart('S3'), bpart('S4'))), CHANGE)).at(-1)).toEqual(['S4', 'placing']);
  });

  it('keeps the notes of the stored check and adds the ones the change fixed', () => {
    const repair = { moved_items: 0, parts_before: 3, parts_after: 3, findings: [{ id: 'F0', text: 'old', state: 'fixed', did: ['Earlier fix'], parts: ['S3'] }] };
    const o = liveFrom({ ...s, repair }, draftOf(...opening, finding('fixed', ['Moved R2'], ['S2'])), CHANGE);
    expect(o.parts.map((p) => p.note)).toEqual([undefined, 'Fixed while drafting: Moved R2', 'Fixed while drafting: Earlier fix']);
  });
});

describe('the marks of a change', () => {
  const s = stored([part('S1', { items: [item('R1', { main: 'S1' })] }), part('S2')]);
  it('flashes the parts whose item count changed, or that just became ready, and no others', () => {
    const before = liveFrom(s, draftOf(parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1'))), FULL('place'));
    const after = liveFrom(s, draftOf(parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1'), bitem('R2', 'S2'))), FULL('place'));
    expect(countChanges(before, after)).toEqual(['S2']);
    const ready = liveFrom(s, draftOf(parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1'), bitem('R2', 'S2'))), FULL('finish'));
    expect(countChanges(after, ready)).toEqual(['S1', 'S2']);
    const added = liveFrom(s, draftOf(parts(bpart('S1'), bpart('S2'), bpart('S3')), items(bitem('R1', 'S1'))), FULL('find'));
    expect(countChanges(before, added)).toEqual(['S3']); // a section that has just appeared
    expect(countChanges(null, after)).toEqual([]);
    expect(withFlash(after, ['S2']).parts.map((p) => p.flash)).toEqual([undefined, true]);
    expect(withFlash(after, [])).toBe(after);
  });
});

describe('what the run says about itself', () => {
  it('knows a full make by its steps, and the stage by the head of the latest one', () => {
    const p = (texts: string[]) => runFacts(outlineProgress(texts));
    expect(p([])).toEqual({ full: false, phase: '' });
    expect(p(['Placed 3 items'])).toEqual({ full: false, phase: '' });
    expect(p(['Step 1 of 5: Reading what the buyer asks for'])).toEqual({ full: true, phase: 'read' });
    expect(p(['Step 3 of 5: Placing each requirement in a part']).phase).toBe('place');
    expect(p(['Step 4 of 5: Checking the outline and putting it right']).phase).toBe('check');
    expect(p(['Step 5 of 5: Putting the outline together']).phase).toBe('finish');
    expect(p(['Step 5 of 5: Writing what goes in each part']).phase).toBe('');  // no stage of the outline writes a plan now
  });
});

describe('withPartLinks', () => {
  const ps = [{ key: 'S1', title: 'Pricing' }, { key: 'S2', title: 'Pricing schedule' }];
  it('cuts a line at the titles it names, the longest title first', () => {
    expect(withPartLinks('Moved R2 to Pricing schedule from Pricing', ps)).toEqual(['Moved R2 to ', ps[1], ' from ', ps[0]]);
    expect(withPartLinks('Nothing named', ps)).toEqual(['Nothing named']);
    expect(withPartLinks('', ps)).toEqual([]);
  });
});
