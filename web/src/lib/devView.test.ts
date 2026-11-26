import { describe, expect, it } from 'vitest';
import type { LogEvent, ReportDoc, SessionRow } from '../api/blobs';
import { defaultSession, eventName, eventWords, num, secondsWords, sessionStart, tokenTotals } from './devView';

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
    expect(eventWords(event({ event: 'llm_call', purpose: 'loop', round: 1, messages: 6 }))).toBe('loop, round 1, 6 messages');
    expect(eventWords(event({ event: 'plan', steps: [{}, {}], findings: 'Found it.' }))).toBe('2 steps. Found it.');
    expect(eventWords(event({ event: 'turn_end' }))).toBe('');
    expect(eventWords(event({ event: 'assistant_message', text: 'x'.repeat(200) }))).toHaveLength(160);
    expect(eventName(event({ event: 'user_message' }))).toBe('user message');
  });

  it('open on the current session, else the newest, else none', () => {
    expect(defaultSession([session('a'), session('b', true)])).toBe('b');
    expect(defaultSession([session('a'), session('b')])).toBe('a');
    expect(defaultSession([])).toBe('');
    expect(sessionStart(session('a', true))).toMatch(/\(current\)$/);
  });
});
