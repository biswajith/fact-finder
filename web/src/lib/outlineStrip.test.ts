import { describe, expect, it } from 'vitest';
import { applyBuild, emptyDraft, type BuildItem, type BuildPart, type OutlineDraft } from './outlineBuild';
import { liveFrom, type Phase } from './outlineLive';
import { partNumbers } from './outlinePageView';
import { planRows, type SectionRow } from './outlinePlan';
import { CHANGE_STEPS, FULL_STEPS, stripOf, totalOf, type StripIn } from './outlineStrip';

type Ev = { kind: string } & Record<string, unknown>;
const draftOf = (...events: Ev[]): OutlineDraft => events.reduce(applyBuild, emptyDraft());
const bpart = (key: string, over: Partial<BuildPart> = {}): BuildPart => ({ key, title: key, group: '', added: false, purpose: '', ...over });
const bitem = (label: string, main: string, over: Partial<BuildItem> = {}): BuildItem => ({ label, text: `${label} words`, list: 'requirement', main, also: [], where: main ? 'part' : 'not_placed', ...over });
const read = { kind: 'read', counts: { requirements: 90, gates: 4, criteria: 2, rules: 0 } };
const prescribed = { kind: 'prescribed', titles: ['A', 'B', 'C', 'D'] };
const parts = (...ps: BuildPart[]) => ({ kind: 'parts', parts: ps });
const items = (...xs: BuildItem[]) => ({ kind: 'items', items: xs });
const finding = (state: string, did: string[], text = 'R2 is in the wrong part') => ({ kind: 'finding', id: 'F1', text, state, did, parts: ['S1'] });

const strip = (phase: Phase, d: OutlineDraft | null, over: Partial<StripIn> = {}) => stripOf({ full: true, phase, changeAt: 0, draft: d, said: '', current: undefined, asking: 0, ...over });
const states = (s: ReturnType<typeof stripOf>) => s.steps.map((x) => `${x.name.split(' ')[0]}:${x.state}`);

describe('the strip', () => {
  it('step 1 reads with no count until the documents are read, then says how many were found', () => {
    expect(strip('read', draftOf()).line).toBe('Reading the response format, page limits, forms to return and the scoring.');
    const s = strip('read', draftOf(read));
    expect(s.line).toContain('96 requirements and criteria found so far.');
    expect(s.pct).toBeNull();
    expect(states(s)).toEqual(['Reading:current', 'Finding:ahead', 'Placing:ahead', 'Checking:ahead']);
    expect(totalOf(draftOf(read).counts)).toBe(96);
  });

  it('step 2 counts the sections found of the buyer\'s own, and names no total when the buyer\'s titles are not known', () => {
    const d = draftOf(read, prescribed, parts(bpart('S1'), bpart('S2'), bpart('S9', { added: true })));
    const s = strip('find', d);
    expect(s.line).toMatch(/^2 of 4 so far\. A section can get its owner, reviewer, pages and date as soon as it appears\.$/);
    expect(s.pct).toBe(50);
    expect(states(s)).toEqual(['Reading:done', 'Finding:current', 'Placing:ahead', 'Checking:ahead']);
    const unknown = strip('find', draftOf(parts(bpart('S1'), bpart('S2'))));
    expect(unknown.line).toMatch(/^2 so far\./);
    expect(unknown.pct).toBeNull();
    expect(strip('find', draftOf(read)).line).toMatch(/^Finding the buyer's sections\./);
  });

  it('step 3 counts items placed of all, or only the number placed when the total is not known', () => {
    const d = draftOf(read, parts(bpart('S1')), items(bitem('R1', 'S1'), bitem('R2', 'S1'), bitem('R3', '')));
    const s = strip('place', d);
    expect(s.line).toBe('3 of 96 placed. Counts and "scored by" grow as items land.');
    expect(s.pct).toBe(3);
    expect(strip('place', draftOf(parts(bpart('S1')), items(bitem('R1', 'S1')))).line).toMatch(/^1 placed so far\./);
    expect(strip('place', draftOf(parts(bpart('S1')), items(bitem('R1', 'S1')))).pct).toBeNull();
  });

  it('step 4 says the fix being made, and counts what is for the user; step 5 puts it together', () => {
    const d = draftOf(parts(bpart('S1')), finding('open', []), finding('open', ['Moved R2 to Pricing']));
    const s = strip('check', d, { current: d.findings[0] });
    expect(s.line).toBe("I'm fixing this: Moved R2 to Pricing");
    expect(states(s)).toEqual(['Reading:done', 'Finding:done', 'Placing:done', 'Checking:current']);
    expect(strip('check', draftOf(), { asking: 2 }).line).toMatch(/ 2 for you in "Needs you"\.$/);
    const end = strip('finish', d);
    expect(states(end)).toEqual(['Reading:done', 'Finding:done', 'Placing:done', 'Checking:done']);
    expect([end.line, end.pct]).toEqual(['Putting the outline together.', 100]);
    expect(FULL_STEPS).toHaveLength(4);
  });

  it('a change in words has two steps and says what the tool said', () => {
    const s = strip('', null, { full: false, said: 'placing 142 items' });
    expect(s.steps.map((x) => x.name)).toEqual(CHANGE_STEPS);
    expect([s.line, s.pct, states(s)]).toEqual(['placing 142 items', null, ['Placing:current', 'Putting:ahead']]);
    expect(states(strip('', null, { full: false, changeAt: 1 }))).toEqual(['Placing:done', 'Putting:current']);
  });
});

describe('the Plan rows folded from the build events, step by step', () => {
  const rows = (phase: Phase, ...events: Ev[]) => {
    const o = liveFrom(null, draftOf(...events), { full: true, phase });
    const rs = planRows(o, partNumbers(o.parts), { full: true, phase });
    return { rs, secs: rs.filter((r): r is SectionRow => r.t === 'section'), groups: rs.filter((r) => r.t === 'group').map((r) => r.key) };
  };
  const labels = (r: SectionRow) => r.reqs.map((x) => x.item.label);

  it('has no rows before the sections are found', () => {
    expect(rows('read', read).rs).toEqual([]);
  });
  it('step 2: a row per section, in the buyer\'s order, counts not known yet, no group rows', () => {
    const { secs, groups } = rows('find', read, prescribed, parts(bpart('S1'), bpart('S2')));
    expect(secs.map((s) => [s.key, s.counting, s.total])).toEqual([['S1', 'unknown', 0], ['S2', 'unknown', 0]]);
    expect(groups).toEqual([]);
  });
  it('step 3: requirements land under their sections with growing counts, and a group row appears with its first item', () => {
    const { secs, groups } = rows('place', read, parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1'), bitem('R2', 'S1'), bitem('R9', '', { where: 'left_out' })));
    expect(secs.map((s) => [s.key, s.counting, labels(s)])).toEqual([['S1', 'growing', ['R1', 'R2']], ['S2', 'growing', []]]);
    expect(groups).toEqual(['left']);
  });
  it('step 4: a fix moves an item to its new section, the counts are final, every group row shows', () => {
    const ev = [read, parts(bpart('S1'), bpart('S2')), items(bitem('R1', 'S1'), bitem('R2', 'S1')), finding('open', []), items(bitem('R2', 'S2', { also: ['S1'] })), finding('fixed', ['Moved R2'])];
    const { secs, groups } = rows('check', ...ev);
    expect(secs.map((s) => [s.key, s.counting, labels(s), s.also.map((a) => a.label)])).toEqual([['S1', 'done', ['R1'], ['R2']], ['S2', 'done', ['R2'], []]]);
    expect(groups).toEqual(['whole', 'sending', 'left']);
  });
  it('ready: every section is ready and counted', () => {
    const o = liveFrom(null, draftOf(read, parts(bpart('S1')), items(bitem('R1', 'S1'))), { full: true, phase: 'finish' });
    expect(o.parts.map((p) => p.state)).toEqual(['ready']);
  });
});
