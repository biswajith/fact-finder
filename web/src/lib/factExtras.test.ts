import { describe, expect, it } from 'vitest';
import type { Fact } from '../api/types';
import { agreementOf, internalOnly, levelTitle, originalOf, relationLines, relationsOf, replacedState, votesOf } from './factExtras';

const fact = (over: Record<string, unknown>) => ({ fact_id: 'f1', flags: [], citations: [], ...over }) as unknown as Fact;
const rel = (kind: string, from: string, to: string, rejected = false) =>
  ({ id: `r_${kind}`, kind, from: { doc_id: 'A', unit: 'p1.1', fact_id: from }, to: { doc_id: 'B', unit: 'p2.2', fact_id: to }, rejected });

describe('replacedState', () => {
  it('is null for a current fact, and names the fact that replaced it', () => {
    expect(replacedState(fact({}))).toBeNull();
    expect(replacedState(fact({ flags: ['replaced'], replaced_by: 'f9' }))).toEqual({ kind: 'by', id: 'f9' });
  });

  it('says removed when a REMOVES link points at it, and plain replaced otherwise', () => {
    expect(replacedState(fact({ flags: ['replaced'], replaced_by: '', relations: [rel('REMOVES', 'x', 'f1')] }))).toEqual({ kind: 'removed' });
    expect(replacedState(fact({ flags: ['replaced'], replaced_by: '' }))).toEqual({ kind: 'plain' });
  });
});

describe('relationLines', () => {
  it('words a link from the point of view of the fact', () => {
    const f = fact({ relations: [rel('REPLACES', 'f1', 'f2'), rel('CONFIRMS', 'f3', 'f1')] });
    expect(relationLines(f).map((l) => [l.words, l.other.factId])).toEqual([['Replaces', 'f2'], ['Confirmed by', 'f3']]);
  });

  it('skips a rejected link and shows a link once', () => {
    const f = fact({ relations: [rel('DISAGREES', 'f1', 'f2', true), rel('REPLACES', 'f1', 'f2'), rel('REPLACES', 'f1', 'f2')] });
    expect(relationLines(f)).toHaveLength(1);
    expect(relationsOf(f)).toHaveLength(2);
  });

  it('keeps the passage when no fact stands at the other end', () => {
    const l = relationLines(fact({ relations: [rel('REPLACES', 'f1', '')] }))[0];
    expect([l.other.factId, l.other.docId, l.other.unit]).toEqual(['', 'B', 'p2.2']);
  });
});

describe('the readings and the first text', () => {
  it('reads the votes, the agreement and what the fact said before it was edited', () => {
    const f = fact({ votes: ['B', 'B', 3], agreement: '2/3', original: { text: 'old', category: 'R' } });
    expect(votesOf(f)).toEqual(['B', 'B']);
    expect(agreementOf(f)).toBe('2/3');
    expect(originalOf(f)).toEqual({ text: 'old', category: 'R' });
    expect(originalOf(fact({ original: null }))).toBeNull();
  });
});

describe('internalOnly', () => {
  it('is true only when there is a citation and every one is internal', () => {
    const c = (visibility: string) => ({ visibility }) as unknown as Fact['citations'][number];
    expect([[], [c('internal')], [c('internal'), c('external')], [c('external')]].map(internalOnly)).toEqual([false, true, false, false]);
  });
});

describe('levelTitle', () => {
  it('says what each of the four levels means, and nothing for no level', () => {
    expect([1, 2, 3, 4].map((n) => levelTitle(n).startsWith(`Level ${n}:`))).toEqual([true, true, true, true]);
    expect([0, null, undefined, 9].map(levelTitle)).toEqual(['', '', '', '']);
  });
});
