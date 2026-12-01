import { describe, expect, it } from 'vitest';
import type { MatrixRow, MatrixView } from '../api/types';
import { counts, groupOf, groupRows, matches, needsConfirm, planText } from './matrixView';

const place = (targets: string[], status = 'suggested') => ({ targets, status, cite: '', why: '' });

function row(key: string, block: string, targets: string[], status = 'suggested', answer = ''): MatrixRow {
  return { key, block, doc_no: 1, ref: key, text: `text ${key}`, source: `words ${key}`, units: [], fact_ids: [], priority: '',
    origin: 'fact', terms: [], page: 1, place: place(targets, status), answer, comment: '' };
}

const view = {
  places: { 'Section 1': 'Section 1: Approach', 'Section 2': 'Section 2: Price', whole: 'Whole proposal', none: 'Not in the proposal' },
  blocks: [{ key: 'b1', label: '3. Scope' }, { key: 'b2', label: '4. Form' }],
  rows: [row('a', 'b2', ['Section 2']), row('b', 'b1', ['Section 1'], 'confirmed', 'comply'), row('c', 'b1', ['whole'], 'cited')],
} as unknown as MatrixView;

describe('the matrix page', () => {
  it('groups rows by the first part that answers them, in outline order, or by their RFP section', () => {
    expect(groupRows(view, 'part').map(([t, rs]) => [t, rs.map((r) => r.key)])).toEqual([
      ['Section 1: Approach', ['b']], ['Section 2: Price', ['a']], ['Whole proposal', ['c']]]);
    expect(groupRows(view, 'block').map(([t, rs]) => [t, rs.map((r) => r.key)])).toEqual([['4. Form', ['a']], ['3. Scope', ['b', 'c']]]);
  });

  it('asks for a check on every place a person has not confirmed', () => {
    expect(needsConfirm(place(['Section 1'], 'cited'))).toBe(true);
    expect(needsConfirm(place(['Section 1'], 'confirmed'))).toBe(false);
    expect(needsConfirm(place([]))).toBe(false);
    expect(counts(view)).toEqual({ rows: 3, open: 2, answered: 1 });
  });

  it('searches the reference, the text and the buyer’s words', () => {
    expect(matches(row('M-1', 'b', []), 'words m-1')).toBe(true);
    expect(matches(row('M-1', 'b', []), 'other')).toBe(false);
  });

  it('says what drafting will ask', () => {
    expect(planText({ blocks: [2, 3], crosswalk: true, places: 1, calls: 4 })).toBe(
      "cut 2 documents into sections, then say where each section is answered, then suggest a place for each row its section does not place (1 call)");
    expect(groupOf('block')).toBe('block');
    expect(groupOf('x')).toBe('part');
  });
});
