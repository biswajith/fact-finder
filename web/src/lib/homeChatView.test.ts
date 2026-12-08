import { describe, expect, it } from 'vitest';
import { askedContext, dividerBefore, LIMIT_MESSAGE, mentionOf, modeLine, namesOf, rankForPicker, refusal, startersFor, withoutMention, workLine, type PickBid } from './homeChatView';

const bid = (id: string, more: Partial<PickBid> = {}): PickBid => ({ bid_id: id, name: id[0].toUpperCase() + id.slice(1), customer: '', state: 'ready', pinned: false, modified: '2026-01-01', ...more });
const nameOf = (id: string) => id[0].toUpperCase() + id.slice(1);

describe('dividerBefore', () => {
  const msgs = [{ context: [] }, { context: ['durham'] }, { context: ['caldera', 'durham'] }, { context: ['durham', 'caldera'] }, { context: [] }];
  it('has none before the first message', () => expect(dividerBefore(msgs, 0, nameOf)).toBeNull());
  it('names the bids when they change', () => expect(dividerBefore(msgs, 1, nameOf)).toBe('Now about Durham'));
  it('lists several with "and"', () => expect(dividerBefore(msgs, 2, nameOf)).toBe('Now about Caldera and Durham'));
  it('ignores the order of the bids', () => expect(dividerBefore(msgs, 3, nameOf)).toBeNull());
  it('says all when the context is emptied', () => expect(dividerBefore(msgs, 4, nameOf)).toBe('Now about all your narrative proposals'));
});

describe('text lines', () => {
  it('joins names', () => expect([namesOf([]), namesOf(['A']), namesOf(['A', 'B']), namesOf(['A', 'B', 'C'])]).toEqual(['', 'A', 'A and B', 'A, B and C']));
  it('counts the lookups and names each bid once', () => {
    const steps = [{ name: 'a', label: 'x', ok: true, bid: 'durham' }, { name: 'a', label: 'x', ok: true, bid: 'caldera' }, { name: 'b', label: 'y', ok: false, bid: 'durham' }];
    expect(workLine(steps, nameOf)).toBe('Looked in Durham and Caldera · 3 lookups · 1 failed');
    expect(workLine(steps.slice(0, 1), nameOf, true)).toBe('Looking in Durham · 1 lookup');
    expect(workLine([{ name: 'list_bids', label: 'x', ok: true }], nameOf)).toBe('Looked through your narrative proposals · 1 lookup');
    expect(workLine([], nameOf)).toBeNull();
  });
  it('has a mode line and starters for each size of context', () => {
    expect(modeLine([])).toBe('Questions across all your narrative proposals · read only');
    expect(modeLine(['Durham'])).toBe('Looks up Durham · read only');
    expect(modeLine(['A', 'B'])).toBe('Compares narrative proposals · read only');
    expect(startersFor(0)).toHaveLength(3);
    expect(startersFor(1)).toEqual(['When are proposals due and how do we send them?']);
    expect(startersFor(2)).toContain('Compare payment terms and insurance levels');
  });
});

describe('picker rules', () => {
  it('lists pinned, then the most recent, then the rest by name, each bid once', () => {
    const bids = [
      bid('zeta', { modified: '2026-03-01' }), bid('alpha', { pinned: true }), bid('beta', { modified: '2026-02-01' }),
      bid('gamma', { modified: '2026-04-01' }), bid('delta', { modified: '2026-05-01' }), bid('eps'),
    ];
    const rows = rankForPicker(bids, '');
    expect(rows.map((r) => `${r.group}:${r.bid.bid_id}`)).toEqual(['Pinned:alpha', 'Recent:delta', 'Recent:gamma', 'Recent:zeta', 'All:beta', 'All:eps']);
  });
  it('filters by name or customer', () => {
    const rows = rankForPicker([bid('durham', { customer: 'County' }), bid('caldera', { customer: 'Ward' })], 'war');
    expect(rows.map((r) => r.bid.bid_id)).toEqual(['caldera']);
  });
  it('refuses a bid being read, one already in, and a sixth', () => {
    expect(refusal(bid('a', { state: 'reading' }), [])).toBe('Still being read');
    expect(refusal(bid('a'), ['a'])).toBe('Already in the chat');
    expect(refusal(bid('a'), ['b', 'c', 'd', 'e', 'f'])).toBe(LIMIT_MESSAGE);
    expect(refusal(bid('a'), ['b'])).toBeNull();
    expect(refusal(bid('a', { state: 'documents' }), [])).toBeNull();
  });
  it('reads the @name being typed', () => {
    expect(mentionOf('compare @dur')).toBe('dur');
    expect(mentionOf('@')).toBe('');
    expect(mentionOf('mail a@b.com now')).toBeNull();
    expect(withoutMention('compare @dur')).toBe('compare ');
  });
  it('sets the bids of an "ask": once each, none being read, at most five, with what was left out', () => {
    const bids = ['a', 'b', 'c', 'd', 'e', 'f'].map((i) => bid(i)).concat([bid('r', { state: 'reading' })]);
    expect(askedContext(['a', 'a', 'b', 'nope'], bids)).toEqual({ context: ['a', 'b'], notice: '' });
    expect(askedContext(['a', 'r'], bids)).toEqual({ context: ['a'], notice: 'R is still being read' });
    expect(askedContext(['a', 'b', 'c', 'd', 'e', 'f'], bids)).toEqual({ context: ['a', 'b', 'c', 'd', 'e'], notice: LIMIT_MESSAGE });
  });
});
