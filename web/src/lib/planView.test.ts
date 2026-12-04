import { describe, expect, it } from 'vitest';
import { busyLabel, carriedOutPlans, changeWord, isFactId, planLines, planMessage, planOf, workLabel } from './planView';

const TEXT = 'Plan:\n1. Change [f_aec41fd5ff] to state the number in full\n2. Answer\n\nI am assuming: You meant the RFP.\n\nShall I go ahead? You can also tell me what to change.';

describe('planOf', () => {
  it('has no plan for an ordinary answer', () => {
    expect(planOf('The go-live is in 2026.', null)).toBeNull();
    expect(planOf('The go-live is in 2026.', { status: 'approved', steps: [] })).toBeNull();
  });

  it('takes the steps from the server and leaves the plan lines, the assumption and the question out of the words', () => {
    const p = planOf(TEXT, { status: 'awaiting_approval', steps: [{ step: 'Change [f_aec41fd5ff] to state the number in full', done: false }, { step: 'Answer', done: true }], assumed: 'You meant the RFP.', changes: [{ op: 'edit', id: 'f_aec41fd5ff' }] });
    expect(p?.steps.map((s) => [s.text, s.done])).toEqual([['Change [f_aec41fd5ff] to state the number in full', false], ['Answer', true]]);
    expect(p).toMatchObject({ awaiting: true, assumed: 'You meant the RFP.', changes: [{ op: 'edit', id: 'f_aec41fd5ff' }], body: '' });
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
    const all = planOf('Done.', { steps: [{ step: 'Look it up', done: true }, { step: 'Answer', done: true }] })!;
    expect(workLabel(all, [])).toBe('Worked through 2 steps');
    expect(workLabel(plan, [], true)).toBe('Working through 2 steps · 1 done');
    expect(workLabel(all, [{ name: 'search', label: 'Searched', ok: false }])).toBe('Worked through 2 steps · 1 tool failed');
    expect(workLabel({ ...plan, awaiting: true }, [])).toBe('Proposed a plan of 2 steps');
  });

  it('says how many steps were done when the turn is over and not all of them were', () => {
    const some = planOf('Done.', { status: 'approved', steps: [{ step: 'Edit it', done: false }, { step: 'Look it up', done: true }, { step: 'Answer', done: true }] })!;
    expect(workLabel(some, [])).toBe('Did 2 of 3 steps you approved');
    expect(workLabel(some, [{ name: 'edit_fact', label: 'Edited', ok: false }])).toBe('Did 2 of 3 steps you approved · 1 tool failed');
    expect(workLabel(some, [], true)).toBe('Working through 3 steps · 2 done');
    const none = planOf('Done.', { steps: [{ step: 'Answer', done: false }] })!;
    expect(workLabel(none, [])).toBe('Did 0 of 1 step');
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

  it('says what a running turn is doing, from the question to the answer', () => {
    expect(busyLabel('', null, [])).toBe('Reading your question…');
    expect(busyLabel('', null, [{ label: 'Searched the document' }])).toBe('Looking things up…');
    expect(busyLabel('Plan:\n1. Read the dates\n2. Answer', null, [])).toBe('Working through the plan…');
    expect(busyLabel('Plan:\n1. Read the dates\n2. Answer\n\nBids are due', null, [])).toBe('Writing the answer…');
    expect(busyLabel('Bids are due', null, [])).toBe('Writing the answer…');
  });
});

describe('planLines', () => {
  it('puts each step of a one-line plan on its own line', () => {
    expect(planLines({ plan_text: 'Plan: 1. Look up the dates; 2. report them with sources.' })).toBe('1. Look up the dates\n2. report them with sources.');
    expect(planLines({ plan_text: 'Plan: 1) find it 2) fix it' })).toBe('1) find it\n2) fix it');
  });
  it('numbers the steps of a heavy plan and copes with nothing', () => {
    expect(planLines({ steps: [{ step: 'Find all dates' }, { step: 'Check each' }] })).toBe('1. Find all dates\n2. Check each');
    expect(planLines(null)).toBe('');
  });
});

describe('planMessage', () => {
  it('splits a one-line plan into steps and pulls a long topic list out as items', () => {
    const p = planMessage('Plan: 1. Look up the pricing drivers across the bid documents, including scope, volumes, contract and payment terms, evaluation, and budget signals; 2. summarize each factor and note what the documents do not address.\n\nShall I go ahead? You can also tell me what to change.');
    expect(p).toEqual({
      steps: [
        { text: 'Look up the pricing drivers across the bid documents', items: ['scope', 'volumes', 'contract and payment terms', 'evaluation', 'budget signals'], done: false },
        { text: 'Summarize each factor and note what the documents do not address.', items: [], done: false },
      ],
      rest: 'Shall I go ahead? You can also tell me what to change.',
    });
  });

  it('reads a numbered plan with done steps', () => {
    const p = planMessage('Plan:\n1. [done] find the dates\n2. report them\n\nShall I go ahead?');
    expect(p?.steps.map((s) => [s.text, s.done])).toEqual([['Find the dates', true], ['Report them', false]]);
  });

  it('leaves short lists in the sentence and ignores other messages', () => {
    expect(planMessage('Plan: 1. check dates, including May and June; 2. report')?.steps[0].items).toEqual([]);
    expect(planMessage('The plan is fine.')).toBeNull();
  });
});

describe('the changes a plan lists', () => {
  it('words each operation and tells a fact from a conflict or a matrix row', () => {
    expect(['edit', 'delete', 'resolve', 'matrix'].map(changeWord)).toEqual(['Edit', 'Delete', 'Resolve conflict', 'Matrix row']);
    expect(isFactId('f_d1')).toBe(true);
    expect(isFactId('c_12')).toBe(false);
    expect(isFactId('R-4.2')).toBe(false);
  });

  it('keeps the listed changes of the plan, none when it lists none', () => {
    const listed = planOf('Done.', { steps: [{ step: 'Edit it', done: false }], changes: [{ op: 'edit', id: 'f_d1' }, { op: 'matrix', id: 'R-1' }] })!;
    expect(listed.changes).toEqual([{ op: 'edit', id: 'f_d1' }, { op: 'matrix', id: 'R-1' }]);
    expect(planOf('Done.', { steps: [{ step: 'Answer', done: true }] })!.changes).toEqual([]);
  });
});
