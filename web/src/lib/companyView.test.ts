import { describe, expect, it } from 'vitest';
import type { Approval, CompanyRule } from '../api/types';
import { approverLine, approverOption, bodyOf, cardLine, cardState, countLine, pickRule } from './companyView';

const rule = (id: string, over: Partial<CompanyRule> = {}): CompanyRule =>
  ({ id, name: id, words: 'w', approver: 'CFO', no_exceptions: false, on: true, edited_at: '', ...over });

describe('company rules view', () => {
  it('counts the rules and the ones that are on', () => {
    expect(countLine([rule('r1'), rule('r2', { on: false })])).toBe('2 rules · 1 on');
    expect(countLine([rule('r1')])).toBe('1 rule · 1 on');
    expect(countLine([])).toBe('0 rules · 0 on');
  });

  it('says who approves, that nobody can, or that no approver is set', () => {
    expect(approverLine(rule('r1'))).toEqual({ text: 'Approver: CFO', unset: false });
    expect(approverLine(rule('r1', { approver: '', no_exceptions: true }))).toEqual({ text: 'No exceptions', unset: false });
    expect(approverLine(rule('r1', { approver: '' }))).toEqual({ text: 'Approver not set', unset: true });
  });

  it('writes a role with its rule count', () => {
    expect(approverOption('CFO', 1)).toBe('CFO · 1 rule');
    expect(approverOption('CFO', 3)).toBe('CFO · 3 rules');
  });

  it('sends no approver for a rule with no exceptions', () => {
    expect(bodyOf({ name: 'n', words: 'w', approver: 'CFO', no_exceptions: true, on: true }).approver).toBe('');
    expect(bodyOf({ name: 'n', words: 'w', approver: 'CFO', no_exceptions: false, on: true }).approver).toBe('CFO');
  });

  it('picks the named rule, else the first, and none for a new one', () => {
    const rules = [rule('r1'), rule('r2')];
    expect(pickRule(rules, 'r2')?.id).toBe('r2');
    expect(pickRule(rules, 'r9')?.id).toBe('r1');
    expect(pickRule(rules, '')?.id).toBe('r1');
    expect(pickRule(rules, 'new')).toBeNull();
    expect(pickRule([], '')).toBeNull();
  });
});

const card = (bid: string, over: Record<string, unknown>): Approval =>
  ({ bid_id: bid, bid_name: bid, conflict: { id: 'c1', status: 'open', asked: null, resolution: null, ...over } }) as unknown as Approval;

describe('the cards of a rule on bids', () => {
  const answer = (label: string, extra: Record<string, unknown> = {}) => ({ status: 'resolved', resolution: { label, text: '', dismissed: false, ...extra } });

  it('says open, or asked the buyer while it is still open', () => {
    expect(cardState(card('x', {}).conflict)).toBe('open');
    expect(cardState(card('x', { asked: { label: 'Ask the buyer' } }).conflict)).toBe('asked the buyer');
  });

  it('names who approved or declined, from the answer up to its colon', () => {
    expect(cardState(card('x', answer('Approved by VP of Sales: go ahead with 120 days')).conflict)).toBe('approved by VP of Sales');
    expect(cardState(card('x', answer('Declined by CFO: hold to 90 days')).conflict)).toBe('declined by CFO');
  });

  it('says not a real conflict, and settled for an answer with no label', () => {
    expect(cardState(card('x', answer('', { dismissed: true })).conflict)).toBe('not a real conflict');
    expect(cardState(card('x', answer('')).conflict)).toBe('settled');
  });

  it('puts the bid first: "Harbour tender: open"', () => {
    expect(cardLine({ ...card('x', {}), bid_name: 'Harbour tender' })).toBe('Harbour tender: open');
  });
});
