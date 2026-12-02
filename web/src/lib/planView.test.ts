import { describe, expect, it } from 'vitest';
import { carriedOutPlans, planOf, workLabel } from './planView';

const TEXT = 'Plan:\n1. Change [f_aec41fd5ff] to state the number in full\n2. Answer\n\nI am assuming: You meant the RFP.\n\nShall I go ahead? You can also tell me what to change.';

describe('planOf', () => {
  it('has no plan for an ordinary answer', () => {
    expect(planOf('The go-live is in 2026.', null)).toBeNull();
    expect(planOf('The go-live is in 2026.', { status: 'approved', steps: [] })).toBeNull();
  });

  it('takes the steps from the server and leaves the plan lines, the assumption and the question out of the words', () => {
    const p = planOf(TEXT, { status: 'awaiting_approval', steps: [{ step: 'Change [f_aec41fd5ff] to state the number in full', done: false }, { step: 'Answer', done: true }], assumed: 'You meant the RFP.', changes: [{ op: 'edit', id: 'f_aec41fd5ff' }] });
    expect(p?.steps.map((s) => [s.text, s.done])).toEqual([['Change [f_aec41fd5ff] to state the number in full', false], ['Answer', true]]);
    expect(p).toMatchObject({ awaiting: true, assumed: 'You meant the RFP.', changes: 1, body: '' });
  });

  it('reads the steps from the text when the server sent none', () => {
    const p = planOf('Plan:\n1. Look it up\n2. Answer\n\nDone.', null);
    expect(p?.steps.map((s) => s.text)).toEqual(['Look it up', 'Answer']);
    expect(p).toMatchObject({ awaiting: false, body: 'Done.' });
  });

  it('shows the plan of a message that carries only the answer', () => {
    const p = planOf('The go-live is in 2026.', { steps: [{ step: 'Look up the date', done: true }] });
    expect(p?.body).toBe('The go-live is in 2026.');
    expect(p?.steps[0].done).toBe(true);
  });

  it('folds the plan into one line: proposed, working, or worked through', () => {
    const plan = planOf('Done.', { steps: [{ step: 'Look it up', done: true }, { step: 'Answer', done: false }] })!;
    expect(workLabel(plan, [])).toBe('Worked through 2 steps');
    expect(workLabel(plan, [], true)).toBe('Working through 2 steps · 1 done');
    expect(workLabel(plan, [{ name: 'search', label: 'Searched', ok: false }])).toBe('Worked through 2 steps · 1 tool failed');
    expect(workLabel({ ...plan, awaiting: true }, [])).toBe('Proposed a plan of 2 steps');
  });

  it('says when the plan was one the customer approved', () => {
    const plan = planOf('Done.', { status: 'approved', steps: [{ step: 'Answer', done: true }] })!;
    expect(workLabel(plan, [])).toBe('Worked through 1 step you approved');
  });

  it('hides a proposal once its approved answer is there, but not one that was changed or is still waiting', () => {
    const a = (id: string, status?: string) => ({ id, role: 'assistant', planning: status ? { status } : null });
    const u = (id: string) => ({ id, role: 'user' });
    expect(carriedOutPlans([u('1'), a('2', 'awaiting_approval'), u('3'), a('4', 'approved')])).toEqual(new Set(['2']));
    expect(carriedOutPlans([u('1'), a('2', 'awaiting_approval'), u('3'), a('4', 'awaiting_approval')])).toEqual(new Set());
    expect(carriedOutPlans([u('1'), a('2', 'awaiting_approval')])).toEqual(new Set());
  });
});
