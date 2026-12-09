import { describe, expect, it } from 'vitest';
import { monthGrid, monthGrids } from './calendarView';

const ev = (date: string, name = date) => ({ date, name });

describe('monthGrid', () => {
  it('starts weeks on Monday and marks the days of the neighbouring months', () => {
    const g = monthGrid(2026, 12, []); // 1 Dec 2026 is a Tuesday
    expect(g.label).toBe('Dec 2026');
    expect(g.weeks[0].map((d) => [d.date, d.inMonth])).toEqual([
      ['2026-11-30', false], ['2026-12-01', true], ['2026-12-02', true], ['2026-12-03', true], ['2026-12-04', true], ['2026-12-05', true], ['2026-12-06', true],
    ]);
    const last = g.weeks[g.weeks.length - 1];
    expect(last[6]).toMatchObject({ date: '2027-01-03', inMonth: false });
    expect(g.weeks.every((w) => w.length === 7)).toBe(true);
  });
  it('has 29 days in a leap-year February and 28 otherwise', () => {
    const count = (y: number) => monthGrid(y, 2, []).weeks.flat().filter((d) => d.inMonth).length;
    expect(count(2028)).toBe(29);
    expect(count(2026)).toBe(28);
    expect(count(1900)).toBe(28);
  });
  it('needs only four weeks for a February that starts on a Monday', () => {
    expect(monthGrid(2027, 2, []).weeks).toHaveLength(4); // 1 Feb 2027 is a Monday
  });
  it('puts events on the 1st and the 31st on their days, and several on one day', () => {
    const g = monthGrid(2026, 12, [ev('2026-12-01', 'a'), ev('2026-12-31', 'b'), ev('2026-12-31', 'c')]);
    const days = g.weeks.flat();
    expect(days.find((d) => d.date === '2026-12-01')?.events.map((e) => e.name)).toEqual(['a']);
    expect(days.find((d) => d.date === '2026-12-31')?.events.map((e) => e.name)).toEqual(['b', 'c']);
  });
  it('shows an event only on its own day, not again in the neighbour days of the grid', () => {
    const g = monthGrid(2026, 12, [ev('2026-11-30')]);
    expect(g.weeks.flat().filter((d) => d.events.length > 0)).toHaveLength(1);
  });
});

describe('monthGrids', () => {
  it('is empty without events, and ignores events with no valid date', () => {
    expect(monthGrids([])).toEqual([]);
    expect(monthGrids([ev(''), ev('2026-02-30'), ev('soon')])).toEqual([]);
  });
  it('makes one grid per month the events span, with empty months between', () => {
    expect(monthGrids([ev('2026-11-30'), ev('2027-01-02')]).map((g) => g.key)).toEqual(['2026-11', '2026-12', '2027-01']);
  });
  it('makes two grids for events in two neighbouring months', () => {
    const g = monthGrids([ev('2026-01-31'), ev('2026-02-01')]);
    expect(g.map((m) => m.key)).toEqual(['2026-01', '2026-02']);
    expect(g[0].weeks.flat().find((d) => d.date === '2026-01-31')?.events).toHaveLength(1);
    expect(g[1].weeks.flat().find((d) => d.date === '2026-02-01')?.events).toHaveLength(1);
  });
});
