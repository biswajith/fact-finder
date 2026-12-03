import { describe, expect, it } from 'vitest';
import { MONTHS, dayText } from './dates';

describe('dayText', () => {
  it('words a day as it is written, with our own month names', () => {
    expect(dayText('2024-05-10')).toBe('10 May 2024');
    expect(dayText('2024-12-31')).toBe('31 Dec 2024');
    expect(dayText('2026-09-01')).toBe('1 Sep 2026');
  });

  it('has twelve months', () => {
    expect(MONTHS).toHaveLength(12);
  });
});
