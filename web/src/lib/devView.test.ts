import { describe, expect, it } from 'vitest';
import type { LogEvent, ReportDoc, SessionRow } from '../api/blobs';
import type { TurnRow } from './devView';
import { defaultSession, eventName, eventWords, num, secondsWords, sessionStart, tokenTotals, callWords, turnsOf, sessionTotals, cachedShare, tokensShort, stepCost, stepFailed, failureWords } from './devView';

const event = (e: Partial<LogEvent> & { event: string }): LogEvent => ({ seq: 1, at: '', ...e });
const session = (id: string, current = false): SessionRow => ({ session_id: id, started: '2026-11-25T14:51:49Z', run: '', turns: 1, current, totals: { llm_calls: 1, llm_seconds: 0, tool_calls: 0, seconds: 0 } });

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
      .toBe('Looking things up before the plan, round 1: asked for search, about · 20 messages sent');
    expect(eventWords(event({ event: 'llm_call', purpose: 'compose', round: 2, messages: 17, model: 'm', tool_calls: [] })))
      .toBe('Writing the answer, round 2: no tool asked · 17 messages sent');
    expect(eventWords(event({ event: 'llm_call', purpose: 'loop', round: 3, messages: 8 }))).toBe('Carrying out the plan, round 3: failed (no answer) · 8 messages sent');
    expect(eventWords(event({ event: 'llm_call', purpose: 'judge', messages: 2, model: 'm' }))).toBe('judge: no tool asked · 2 messages sent');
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

  it('say the failed calls', () => {
    expect([callWords(5, 1), callWords(4, 0)]).toEqual(['5 (1 failed)', '4']);
  });
});

describe('a session in numbers', () => {
  const turn = (over: Partial<TurnRow>): TurnRow => ({ turn_id: 't', question: 'q', llm_calls: 1, failed_llm: 0, tool_calls: 0, failed_tools: 0, seconds: 2,
    input_tokens: 100, cached_tokens: 50, output_tokens: 10, cost_usd: 0.001, finished: true, ...over });

  it('adds up the turns, and is unpriced when one turn is', () => {
    const t = sessionTotals([turn({}), turn({ finished: false, failed_llm: 1, seconds: 3 })]);
    expect(t).toMatchObject({ turns: 2, answered: 1, seconds: 5, input_tokens: 200, cached_tokens: 100, output_tokens: 20, failed: 1 });
    expect(t.cost_usd).toBeCloseTo(0.002);
    expect(sessionTotals([turn({ cost_usd: null })]).cost_usd).toBeNull();
  });

  it('writes tokens short and the cached share', () => {
    expect([tokensShort(748), tokensShort(12917), tokensShort(138752), tokensShort(1_250_000)]).toEqual(['748', '13k', '139k', '1.3M']);
    expect([cachedShare(89579, 138752), cachedShare(0, 0)]).toEqual(['65%', '0%']);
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
