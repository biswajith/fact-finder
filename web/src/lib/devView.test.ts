import { describe, expect, it } from 'vitest';
import type { LogEvent, ReportDoc } from '../api/blobs';
import type { SessionRow, TimingGroup } from '../api/types';
import type { TurnRow } from './devView';
import { defaultSession, eventName, eventWords, num, secondsWords, sessionStart, tokenTotals, turnsOf, sessionTotals, cachedShare, tokensShort, stepCost, stepFailed, failureWords, faultName, faultKinds, faultCounts, barPieces, barLabel, mostWords, biggestFirst, worthKnowing, stageColour, percent, parallelWords, callState } from './devView';

const event = (e: Partial<LogEvent> & { event: string }): LogEvent => ({ seq: 1, at: '', ...e });
const session = (id: string, current = false): SessionRow => ({ session_id: id, started: '2026-11-25T14:51:49Z', run: '', turns: 1, current, faults: {}, totals: { llm_calls: 1, llm_seconds: 0, tool_calls: 0, seconds: 0 } });

describe('numbers', () => {
  it('group thousands and give a time in seconds or minutes', () => {
    expect(num(34925)).toBe('34,925');
    expect(secondsWords(3.24)).toBe('3.2 s');
    expect(secondsWords(150)).toBe('2.5 min');
  });

  it('add up the tokens and calls of the documents', () => {
    const docs = [{ input_tokens: 10, output_tokens: 2, calls: 1 }, { input_tokens: 5, output_tokens: 1, calls: 3 }] as ReportDoc[];
    expect(tokenTotals(docs)).toEqual({ input: 15, output: 3, calls: 4 });
  });
});

describe('the events of a session', () => {
  it('say what happened in a line', () => {
    expect(eventWords(event({ event: 'user_message', text: 'When is go-live?' }))).toBe('When is go-live?');
    expect(eventWords(event({ event: 'tool', name: 'search', summary: '4 hits' }))).toBe('search: 4 hits');
    const asked = [{ name: 'search', args: {} }, { name: 'about', args: {} }, { name: 'search', args: {} }];
    expect(eventWords(event({ event: 'llm_call', purpose: 'plan_explore', round: 1, messages: 20, model: 'm', tool_calls: asked })))
      .toBe('plan_explore: asked for search, about · 20 messages sent');
    expect(eventWords(event({ event: 'llm_call', purpose: 'plan_explore', round: 1, messages: 20, model: 'm', tool_calls: asked }), 'Looking things up, round 1'))
      .toBe('Looking things up, round 1: asked for search, about · 20 messages sent');
    expect(eventWords(event({ event: 'llm_call', purpose: 'compose', round: 2, messages: 17, model: 'm', tool_calls: [] }), 'Writing the answer'))
      .toBe('Writing the answer: no tool asked · 17 messages sent');
    expect(eventWords(event({ event: 'llm_call', purpose: 'loop', round: 3, messages: 8 }), 'Carrying out the plan, round 3'))
      .toBe('Carrying out the plan, round 3: failed (no answer) · 8 messages sent');
    expect(eventWords(event({ event: 'plan', steps: [{}, {}], findings: 'Found it.' }))).toBe('2 steps. Found it.');
    expect(eventWords(event({ event: 'turn_end' }))).toBe('');
    expect(eventWords(event({ event: 'assistant_message', text: 'x'.repeat(200) }))).toHaveLength(160);
    expect([eventName(event({ event: 'user_message' })), eventName(event({ event: 'llm_call' })), eventName(event({ event: 'turn_end' }))])
      .toEqual(['question', 'model call', 'turn end']);
  });

  it('open on the current session, else the newest, else none', () => {
    expect(defaultSession([session('a'), session('b', true)])).toBe('b');
    expect(defaultSession([session('a'), session('b')])).toBe('a');
    expect(defaultSession([])).toBe('');
    expect(sessionStart(session('a', true))).toMatch(/\(current\)$/);
  });
});

describe('the turns of a session', () => {
  const at = (s: number): string => new Date(Date.UTC(2026, 11, 1, 9, 0, s)).toISOString();
  const events: LogEvent[] = [
    event({ event: 'session' }),
    event({ event: 'user_message', turn_id: 't1', at: at(0), text: 'When is go-live?' }),
    event({ event: 'llm_call', turn_id: 't1', at: at(2), model: 'm', input_tokens: 1000, cached_tokens: 400, output_tokens: 50, cost_usd: 0.001 }),
    event({ event: 'tool', turn_id: 't1', at: at(3), ok: false }),
    event({ event: 'tool', turn_id: 't1', at: at(3), ok: true }),
    event({ event: 'llm_call', turn_id: 't1', at: at(6), model: 'm', input_tokens: 1200, cached_tokens: 1000, output_tokens: 80, cost_usd: 0.002 }),
    event({ event: 'turn_end', turn_id: 't1', at: at(7) }),
    event({ event: 'user_message', turn_id: 't2', at: at(10), text: 'And the due date?' }),
    event({ event: 'llm_call', turn_id: 't2', at: at(11), model: 'm', input_tokens: 900, output_tokens: 10, cost_usd: 0.0005 }),
    event({ event: 'llm_call', turn_id: 't2', at: at(12) }), // failed: no model answered
  ];

  it('add up each question\'s calls, tokens, cost and time, in the order asked', () => {
    const [t1, t2] = turnsOf(events);
    expect(t1).toMatchObject({ question: 'When is go-live?', llm_calls: 2, tool_calls: 2, failed_tools: 1, seconds: 7,
      input_tokens: 2200, cached_tokens: 1400, output_tokens: 130, finished: true });
    expect(t1.cost_usd).toBeCloseTo(0.003);
    expect(t2).toMatchObject({ question: 'And the due date?', llm_calls: 2, failed_llm: 1, finished: false, cost_usd: 0.0005, cached_tokens: 0, seconds: 2 });
    const unpriced = turnsOf([event({ event: 'llm_call', turn_id: 't3', model: 'new', cost_usd: null })]);
    expect(unpriced[0].cost_usd).toBeNull(); // a model with no known price
    expect(turnsOf(events)).toHaveLength(2); // the session line has no turn
  });
});

describe('a session in numbers', () => {
  const turn = (over: Partial<TurnRow>): TurnRow => ({ turn_id: 't', question: 'q', llm_calls: 1, failed_llm: 0, tool_calls: 0, failed_tools: 0, seconds: 2,
    input_tokens: 100, cached_tokens: 50, output_tokens: 10, cost_usd: 0.001, finished: true, faults: [], ...over });

  it('adds up the turns, and is unpriced when one turn is', () => {
    const t = sessionTotals([turn({}), turn({ finished: false, failed_llm: 1, seconds: 3 })]);
    expect(t).toMatchObject({ turns: 2, answered: 1, seconds: 5, input_tokens: 200, cached_tokens: 100, output_tokens: 20, failed: 1 });
    expect(t.cost_usd).toBeCloseTo(0.002);
    expect(sessionTotals([turn({ cost_usd: null })]).cost_usd).toBeNull();
  });

  it('counts the faults the chat flagged, in the strip, on the turn and over every session', () => {
    const fault = (kind: string, turn_id: string, detail = 'why'): LogEvent => event({ event: 'fault', turn_id, kind, detail });
    const [a, b] = turnsOf([event({ event: 'user_message', turn_id: 't1', text: 'q1' }), fault('change_not_made', 't1'), fault('change_not_made', 't1'), fault('raw_code', 't1'),
      event({ event: 'user_message', turn_id: 't2', text: 'q2' })]);
    expect(a.faults).toEqual(['change_not_made', 'change_not_made', 'raw_code']);
    expect(faultKinds(a)).toEqual(['change_not_made', 'raw_code']);
    expect(b.faults).toEqual([]);
    expect(sessionTotals([a, b]).faults).toBe(3);
    expect(faultName('change_not_made')).toBe('change not made');
    expect(eventWords(fault('empty_reply', 't1', '1 model call gave nothing back'))).toBe('empty reply: 1 model call gave nothing back');
    expect(eventName(fault('empty_reply', 't1'))).toBe('fault');
    expect(stepFailed(fault('raw_code', 't1'))).toBe(true);
    const row = (faults: Record<string, number>): SessionRow => ({ ...session('s'), faults });
    expect(faultCounts([row({ raw_code: 1, change_not_made: 2 }), row({ raw_code: 2 }), row({})])).toEqual([['raw_code', 3], ['change_not_made', 2]]);
  });

  it('writes tokens short and the cached share', () => {
    expect([tokensShort(748), tokensShort(12917), tokensShort(138752), tokensShort(1_250_000)]).toEqual(['748', '13k', '139k', '1.3M']);
    expect([cachedShare(89579, 138752), cachedShare(0, 0)]).toEqual(['65%', '0%']);
  });

  it('tells a real failure from an empty draft that a later call replaced (real session s_cab25a508376, call 61 of the turn "update it please")', () => {
    // as logged: round 3 of the loop, 3 characters, no tool, no model, no tokens: the stream was closed at its first piece and compose wrote the reply
    const draft = event({ seq: 61, event: 'llm_call', turn_id: 't1', purpose: 'loop', round: 3, messages: 16, text_chars: 3, seconds: 0.688, call_state: 'replaced' });
    const failed = event({ seq: 9, event: 'llm_call', turn_id: 't1', purpose: 'compose', messages: 8, error: 'TimeoutError: x', call_state: 'failed' });
    expect([callState(draft), callState(failed), callState(event({ event: 'llm_call', model: 'm' })), callState(event({ event: 'llm_call' }))]).toEqual(['replaced', 'failed', '', 'failed']);
    expect(eventWords(draft, 'A draft answer')).toBe('A draft answer: draft, replaced by a later call · 16 messages sent');
    expect(stepCost(draft)).toBe('0.7 s · replaced');
    expect(stepFailed(draft)).toBe(false);
    expect(stepFailed(failed)).toBe(true);
    const turn = turnsOf([event({ event: 'user_message', turn_id: 't1', text: 'update it please' }), draft, event({ seq: 62, event: 'llm_call', turn_id: 't1', purpose: 'compose', model: 'm' })])[0];
    expect([turn.llm_calls, turn.failed_llm]).toEqual([2, 0]);
    expect(failureWords(turn)).toBe('');
    expect(turnsOf([failed])[0].failed_llm).toBe(1);
  });

  it('says what each step took and which failed', () => {
    const call = event({ event: 'llm_call', model: 'm', seconds: 1.1, input_tokens: 6064, cached_tokens: 3000, output_tokens: 47, cost_usd: 0.0006 });
    expect(stepCost(call)).toBe('1.1 s · 6k in (49% cached) · 47 out · $0.0006');
    expect(stepCost(event({ event: 'llm_call', seconds: 7 }))).toBe('7.0 s · no answer');
    expect(stepCost(event({ event: 'tool', seconds: 0.2 }))).toBe('0.2 s');
    expect(stepCost(event({ event: 'user_message' }))).toBe('');
    expect([stepFailed(event({ event: 'llm_call' })), stepFailed(call), stepFailed(event({ event: 'tool', ok: false }))]).toEqual([true, false, true]);
    expect(failureWords({ failed_llm: 1, failed_tools: 2 })).toBe('1 model call failed, 2 tools failed');
    expect(failureWords({ failed_llm: 0, failed_tools: 0 })).toBe('');
  });
});

const group = (g: string, label: string, seconds: number, share: number | null = null, parallel = false): TimingGroup => ({ group: g, label, about: '', calls: 1, seconds, share, usd: 0, parallel });
// The Caldera turn "What are the key dates?" (14.2 s)
const caldera = [group('breakdown', 'Splitting the question', 5.2, 5.2 / 14.2), group('explore: lookups', 'Looking things up', 1.3), group('explore: propose', 'Writing the plan', 2.5),
  group('loop: tick only', 'Only ticking steps off', 1.1), group('compose', 'Writing the answer', 2.7), group('tools', 'Tools', 1.3), group('judge', 'Reading the reply to a plan', 0)];

describe('where the time went', () => {
  it('makes a bar piece for each stage that took time, wide by its seconds, the small ones for the legend only', () => {
    const pieces = barPieces([...caldera, group('loop: draft', 'A draft answer', 0.4)]);
    expect(pieces.map((p) => p.label)).toEqual(['Splitting the question', 'Looking things up', 'Writing the plan', 'Only ticking steps off', 'Writing the answer', 'Tools', 'A draft answer']);
    expect(pieces.reduce((t, p) => t + p.width, 0)).toBeCloseTo(1);
    expect(pieces.filter((p) => p.tiny).map((p) => p.label)).toEqual(['A draft answer']);
    expect(new Set(pieces.map((p) => p.colour)).size).toBe(pieces.length);
    expect(stageColour('breakdown')).toBe(stageColour('breakdown'));
  });

  it('names every stage with its seconds for a screen reader, the small ones too', () => {
    expect(barLabel(barPieces(caldera))).toBe('Time by stage: Splitting the question 5.2 s, Looking things up 1.3 s, Writing the plan 2.5 s, Only ticking steps off 1.1 s, Writing the answer 2.7 s, Tools 1.3 s');
  });

  it('says what took most of the time and when the first words showed', () => {
    expect(mostWords(caldera, 11.9)).toBe('Most of the time: Splitting the question, 5.2 s (37%). The first words showed at 11.9 s.');
    expect(mostWords(caldera, null)).toBe('Most of the time: Splitting the question, 5.2 s (37%).');
    expect(mostWords([group('judge', 'x', 0)], 1)).toBe('');
    expect(biggestFirst(caldera).map((g) => g.label).slice(0, 2)).toEqual(['Splitting the question', 'Writing the answer']);
    expect(percent(null)).toBe('-');
  });

  it('lists the counts worth knowing only when they are not zero', () => {
    const none = { turns: 4, from_lookups: 0, drafts: 0, tick_only: 0, refused: [] };
    expect(worthKnowing(none)).toEqual([]);
    expect(worthKnowing({ ...none, from_lookups: 1, drafts: 2, tick_only: 1, refused: [{ reason: 'propose_plan: no changes listed', count: 3 }] })).toEqual([
      '1 of 4 questions were answered from the lookups alone.', '2 draft answers were written and then replaced.', '1 round only ticked steps off.',
      '3 plan calls were refused: propose_plan: no changes listed (3).']);
  });
});

describe('a turn whose tool made many calls at once (real session s_cab25a508376, the first outline build: 190.3 s)', () => {
  // As the server groups it: the stages of the turn itself, and the outline's calls made inside the one `outline` tool (181.8 s). Added up,
  // those calls come to 560 s: that was 295% of the turn, and the "first words at 12.5 min".
  const turn = [group('breakdown', 'Splitting the question', 2.3, 2.3 / 190.3), group('explore: propose', 'Writing the plan', 1.9, 1.9 / 190.3),
    group('loop: tools', 'Carrying out the plan', 0.9, 0.9 / 190.3), group('loop: tick only', 'Only ticking steps off', 0.9, 0.9 / 190.3),
    group('loop: draft', 'A draft answer', 0.7, 0.7 / 190.3), group('compose', 'Writing the answer', 1.3, 1.3 / 190.3), group('tools', 'Tools', 182.4, 182.4 / 190.3),
    group('outline_plan', 'outline_plan', 263.9, null, true), group('outline_review', 'outline_review', 109.9, null, true), group('outline_place', 'outline_place', 99.4, null, true)];

  it('makes the bar and the shares from the turn\'s own stages: they fill the turn once, not three times', () => {
    const pieces = barPieces(turn);
    expect(pieces.map((p) => p.group)).not.toContain('outline_plan');
    expect(pieces.reduce((t, p) => t + p.seconds, 0)).toBeCloseTo(190.4, 1);
    expect(pieces.reduce((t, p) => t + p.width, 0)).toBeCloseTo(1);
    expect(turn.filter((g) => !g.parallel).reduce((t, g) => t + (g.share ?? 0), 0)).toBeLessThanOrEqual(1.001);
    expect(turn.filter((g) => g.parallel).every((g) => g.share === null)).toBe(true);
  });

  it('names the biggest stage of the turn, not the calls added up, and says the added-up calls ran in parallel', () => {
    expect(biggestFirst(turn).map((g) => g.group).slice(0, 2)).toEqual(['tools', 'breakdown']);
    expect(biggestFirst(turn).map((g) => g.group).slice(-3)).toEqual(['outline_plan', 'outline_review', 'outline_place']);
    expect(mostWords(turn, 190.0)).toBe('Most of the time: Tools, 3.0 min (96%). The first words showed at 3.2 min.');
    expect(parallelWords(turn)).toBe('Calls in parallel inside tools, seconds added up: outline_plan 4.4 min, outline_review 1.8 min, outline_place 1.7 min.');
    expect(parallelWords(caldera)).toBe('');
  });
});
