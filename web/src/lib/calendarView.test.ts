import { describe, expect, it } from 'vitest';
import { daysInMonth, monthGrids, parseDate } from './calendarView';

const ev = (date: string, name = date) => ({ date, name });
const inMonthDates = (g: ReturnType<typeof monthGrids>[number]) => g.weeks.flat().filter((d) => d.inMonth).map((d) => d.date);

describe('monthGrids', () => {
  it('shows an event over several days on each of them, across a month boundary', () => {
    const grids = monthGrids([{ date: '2026-03-30', end: '2026-04-02', name: 'Interviews' }, ev('2026-04-20')]);
    expect(grids.map((g) => g.key)).toEqual(['2026-03', '2026-04']);
    const on = (g: (typeof grids)[number]) => g.weeks.flat().filter((d) => d.inMonth && d.events.some((e) => e.name === 'Interviews')).map((d) => d.date);
    expect(on(grids[0])).toEqual(['2026-03-30', '2026-03-31']);
    expect(on(grids[1])).toEqual(['2026-04-01', '2026-04-02']);
  });

  it('shows an event whose end is missing, empty, invalid or before its date on its own day only', () => {
    for (const end of [undefined, '', 'soon', '2026-03-01']) {
      const [g] = monthGrids([{ date: '2026-03-10', end, name: 'E' }]);
      expect(g.weeks.flat().flatMap((d) => d.events)).toHaveLength(1);
    }
  });

  it('has no grid for no events', () => expect(monthGrids([])).toEqual([]));

  it('leaves out undated and invalid events', () => {
    expect(monthGrids([ev(''), ev('soon'), ev('2026-13-01'), ev('2026-02-30'), ev('2025-02-29'), ev('2026-1-5')])).toEqual([]);
    const g = monthGrids([ev('bad'), ev('2026-03-10')]);
    expect(g).toHaveLength(1);
    expect(g[0].weeks.flat().flatMap((d) => d.events)).toHaveLength(1);
  });

  it('starts weeks on Monday and marks neighbouring days', () => {
    // 1 December 2026 is a Tuesday; 31 December is a Thursday.
    const [g] = monthGrids([ev('2026-12-15')]);
    expect(g.key).toBe('2026-12');
    expect(g.weeks.every((w) => w.length === 7)).toBe(true);
    expect(g.weeks[0].map((d) => d.date)).toEqual(['2026-11-30', '2026-12-01', '2026-12-02', '2026-12-03', '2026-12-04', '2026-12-05', '2026-12-06']);
    expect(g.weeks[0][0].inMonth).toBe(false);
    expect(g.weeks[0][1].inMonth).toBe(true);
    const lastWeek = g.weeks[g.weeks.length - 1];
    expect(lastWeek[6].date).toBe('2027-01-03');
    expect(lastWeek[6].inMonth).toBe(false);
    expect(inMonthDates(g)).toHaveLength(31);
  });

  it('needs no leading days when the 1st is a Monday', () => {
    // 1 June 2026 is a Monday and 30 June a Tuesday.
    const [g] = monthGrids([ev('2026-06-01')]);
    expect(g.weeks[0][0]).toMatchObject({ date: '2026-06-01', inMonth: true });
    expect(g.weeks).toHaveLength(5);
  });

  it('has 29 days in a leap-year February and 28 otherwise', () => {
    expect(inMonthDates(monthGrids([ev('2028-02-10')])[0])).toHaveLength(29);
    expect(inMonthDates(monthGrids([ev('2026-02-10')])[0])).toHaveLength(28);
    expect(inMonthDates(monthGrids([ev('1900-02-10')])[0])).toHaveLength(28);
    expect(inMonthDates(monthGrids([ev('2000-02-29')])[0])).toHaveLength(29);
  });

  it('puts events on the 1st and the 31st', () => {
    const [g] = monthGrids([ev('2026-01-01', 'a'), ev('2026-01-31', 'b')]);
    const days = g.weeks.flat();
    expect(days.find((d) => d.date === '2026-01-01' && d.inMonth)?.events.map((e) => e.name)).toEqual(['a']);
    expect(days.find((d) => d.date === '2026-01-31' && d.inMonth)?.events.map((e) => e.name)).toEqual(['b']);
  });

  it('keeps several events of a day in their order', () => {
    const [g] = monthGrids([ev('2026-05-05', 'x'), ev('2026-05-05', 'y')]);
    expect(g.weeks.flat().find((d) => d.date === '2026-05-05')?.events.map((e) => e.name)).toEqual(['x', 'y']);
  });

  it('makes one grid per month from the first to the last, empty months included', () => {
    const gs = monthGrids([ev('2026-12-20'), ev('2027-02-03')]);
    expect(gs.map((g) => g.key)).toEqual(['2026-12', '2027-01', '2027-02']);
    expect(gs[1].weeks.flat().flatMap((d) => d.events)).toEqual([]);
  });

  it('shows an event only in its own month, not on a neighbour day of another grid', () => {
    const gs = monthGrids([ev('2026-11-30'), ev('2026-12-01')]);
    const nov30InDec = gs[1].weeks.flat().find((d) => d.date === '2026-11-30');
    expect(nov30InDec).toMatchObject({ inMonth: false, events: [] });
  });
});

describe('parseDate and daysInMonth', () => {
  it('accepts real dates only', () => {
    expect(parseDate('2028-02-29')).toEqual({ year: 2028, month: 2, day: 29 });
    expect(parseDate('2026-02-29')).toBeNull();
    expect(parseDate('2026-04-31')).toBeNull();
    expect(parseDate('2026-00-10')).toBeNull();
  });
  it('knows month lengths', () => {
    expect([1, 2, 4, 12].map((m) => daysInMonth(2026, m))).toEqual([31, 28, 30, 31]);
  });
});
