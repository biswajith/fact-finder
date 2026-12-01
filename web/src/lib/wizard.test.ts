import { describe, expect, it } from 'vitest';
import { rememberJob, rememberedJob, startWizard, wizardReducer } from './wizard';

describe('the wizard', () => {
  it('moves between steps and keeps the accuracy', () => {
    let w = startWizard('details', null);
    w = wizardReducer(w, { type: 'go', step: 'documents' });
    w = wizardReducer(w, { type: 'votes', votes: 5 });
    expect(w).toEqual({ step: 'documents', votes: 5, jobId: null });
  });

  it('goes to the run when reading starts', () => {
    const w = wizardReducer(startWizard('review', null), { type: 'started', jobId: 'j1' });
    expect(w).toMatchObject({ step: 'run', jobId: 'j1' });
  });

  it('forgets a job the server no longer knows and goes back to the bid\'s step', () => {
    const w = wizardReducer(startWizard('run', 'j1'), { type: 'lost', step: 'review' });
    expect(w).toEqual({ step: 'review', votes: 3, jobId: null });
  });
});

describe('the remembered job', () => {
  const store = () => {
    const m = new Map<string, string>();
    return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v), removeItem: (k: string) => void m.delete(k) };
  };

  it('is kept for each bid and forgotten on request', () => {
    const s = store();
    rememberJob('a', 'j1', s);
    rememberJob('b', 'j2', s);
    expect([rememberedJob('a', s), rememberedJob('b', s), rememberedJob('c', s)]).toEqual(['j1', 'j2', null]);
    rememberJob('a', null, s);
    expect(rememberedJob('a', s)).toBeNull();
  });

  it('is simply absent when storage fails', () => {
    const broken = { getItem: () => { throw new Error('no'); }, setItem: () => { throw new Error('no'); }, removeItem: () => { throw new Error('no'); } };
    expect(rememberedJob('a', broken)).toBeNull();
    expect(() => rememberJob('a', 'j', broken)).not.toThrow();
    expect(rememberedJob('a', null)).toBeNull();
  });
});
