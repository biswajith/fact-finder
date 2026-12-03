import { describe, expect, it } from 'vitest';
import { patchOf, type FactFormValues } from './factPatch';

const fact = { text: 'Go-live is in 2026.', category: 'D', note: '', flags: ['risk', 'unclear'] };
const form = (change: Partial<FactFormValues> = {}): FactFormValues => ({ ...fact, reason: '', citationIds: '', ...change });

describe('patchOf', () => {
  it('is empty when nothing changed, whatever the order of the flags and a reason typed', () => {
    expect(patchOf(fact, form())).toEqual({});
    expect(patchOf(fact, form({ flags: ['unclear', 'risk'], reason: 'just looking' }))).toEqual({});
  });

  it('holds only what changed, with the trimmed reason', () => {
    expect(patchOf(fact, form({ text: 'Go-live is in 2027.', reason: ' buyer said so ' }))).toEqual({ text: 'Go-live is in 2027.', reason: 'buyer said so' });
    expect(patchOf(fact, form({ category: 'S', note: 'n', flags: ['risk'] }))).toEqual({ category: 'S', note: 'n', flags: ['risk'] });
  });
});
