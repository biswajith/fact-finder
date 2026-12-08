import { describe, expect, it } from 'vitest';
import { readSince, writeVisit } from './lastVisit';

const memory = () => {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v) };
};
const NOW = new Date('2026-12-08T09:00:00Z');

describe('the last visit', () => {
  it('is seven days back on a first visit', () => {
    expect(readSince(memory(), NOW)).toBe('2026-12-01T09:00:00.000Z');
  });

  it('is the time written when the home page was left', () => {
    const s = memory();
    writeVisit(s, new Date('2026-12-05T17:30:00Z'));
    expect(readSince(s, NOW)).toBe('2026-12-05T17:30:00.000Z');
  });

  it('falls back to seven days for a stored value that is not a time or lies in the future, and without storage', () => {
    const s = memory();
    s.setItem('rfp-facts:last-visit', 'yesterday');
    expect(readSince(s, NOW)).toBe('2026-12-01T09:00:00.000Z');
    writeVisit(s, new Date('2027-01-01T00:00:00Z'));
    expect(readSince(s, NOW)).toBe('2026-12-01T09:00:00.000Z');
    expect(readSince(null, NOW)).toBe('2026-12-01T09:00:00.000Z');
  });
});
