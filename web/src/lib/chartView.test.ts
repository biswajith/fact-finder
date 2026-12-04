import { describe, expect, it } from 'vitest';
import type { Chart, ChartPoint, ChartTask } from '../api/types';
import { axes, cardPlace, countedFrom, countedText, detail, gantt, seriesOf, ticks, toggleSeries, todayIso, whenText } from './chartView';

const p = (label: string, value: number, series = ''): ChartPoint => ({ label, value, series, fact_ids: ['f_0123456789'], disputed: false });
const t = (task: string, start: string, end: string, extra: Partial<ChartTask> = {}): ChartTask =>
  ({ task, start, end, fact_ids: [], estimated: false, after: '', offset: '', disputed: false, ...extra });

describe('chartView', () => {
  it('keeps labels and series in the order they first appear', () => {
    const points = [p('2026', 2, 'B'), p('2025', 1, 'A'), p('2026', 3, 'A')];
    expect(axes(points)).toEqual({ labels: ['2026', '2025'], series: ['B', 'A'] });
  });

  it('gives round ticks from zero up to at least the highest value, and below zero when a value is', () => {
    expect(ticks([1200, 2500])).toEqual([0, 500, 1000, 1500, 2000, 2500]);
    expect(ticks([-3, 7])).toEqual([-4, -2, 0, 2, 4, 6, 8]);
    expect(ticks([0])).toEqual([0, 1]);
  });

  it('places tasks in date order on one line, a task with no end as a milestone, with month ticks between', () => {
    const { rows, months } = gantt([
      t('Discovery', '2026-01-05', '2026-02-27'),
      t('Go-live', '2026-06-01', ''),
    ]);
    expect(rows[0].from).toBeGreaterThan(0);
    expect(rows[0].from).toBeLessThan(rows[0].to);
    expect(rows[0].to).toBeLessThan(rows[1].from);
    expect(rows[1].to).toBeLessThan(1);
    expect(rows.map((r) => r.milestone)).toEqual([false, true]);
    expect(months.map((m) => m.label)).toEqual(['Jan 26', 'Feb 26', 'Mar 26', 'Apr 26', 'May 26', 'Jun 26']);
  });

  it('ticks each Monday when the tasks cross fewer than two months', () => {
    const { months } = gantt([t('Questions', '2024-05-10', '2024-05-24')]);
    expect(months.map((m) => m.label)).toEqual(['13 May', '20 May', '27 May']);
  });

  it('says when a task is, and that a counted one is about then and counted from what', () => {
    expect(whenText(t('Q', '2024-05-10', '2024-05-24'))).toBe('10 May 2024 to 24 May 2024');
    expect(whenText(t('Due', '2024-06-10', ''))).toBe('10 Jun 2024');
    expect(whenText(t('Shortlist', '2024-07-10', '', { estimated: true, after: 'Proposals due', offset: '30 days' })))
      .toBe('about 10 Jul 2024 (30 days after Proposals due)');
  });

  it('puts today on the time line when it is inside, and gives none when it is not', () => {
    const tasks = [t('Questions', '2024-05-10', '2024-05-24'), t('Due', '2024-06-10', '')];
    expect(gantt(tasks, 8, '2024-05-31').today).toBeGreaterThan(gantt(tasks, 8, '2024-05-12').today ?? 1);
    expect(gantt(tasks, 8, '2024-05-31').today).toBeLessThan(1);
    expect(gantt(tasks, 8, '2026-12-04').today).toBeNull();
    expect(gantt(tasks, 8, '2020-01-01').today).toBeNull();
    expect(gantt(tasks).today).toBeNull();
  });

  it('finds the tasks a counted one comes from, nearest first, and never loops', () => {
    const tasks = [
      t('Due', '2024-06-10', ''),
      t('Short-list', '2024-07-10', '', { estimated: true, after: 'Due', offset: '30 days' }),
      t('Talks', '2024-09-08', '', { estimated: true, after: 'Short-list', offset: '60 days' }),
    ];
    expect(countedFrom(tasks, 0)).toEqual([]);
    expect(countedFrom(tasks, 1)).toEqual([0]);
    expect(countedFrom(tasks, 2)).toEqual([1, 0]);
    const loop = [t('A', '2024-01-01', '', { after: 'B' }), t('B', '2024-01-02', '', { after: 'A' })];
    expect(countedFrom(loop, 0)).toEqual([1]);
    expect(countedFrom([t('X', '2024-01-01', '', { after: 'Missing' })], 0)).toEqual([]);
    expect(countedText(['Short-list', 'Due'])).toBe('This date is counted from Short-list, which is counted from Due.');
    expect(countedText([])).toBe('');
  });

  it('hides and shows a series, and keeps at least one shown', () => {
    const all = ['A', 'B', 'C'];
    const one = toggleSeries(new Set(), 'A', all);
    expect([...one]).toEqual(['A']);
    expect([...toggleSeries(one, 'B', all)].sort()).toEqual(['A', 'B']);
    expect([...toggleSeries(new Set(['A', 'B']), 'C', all)].sort()).toEqual(['A', 'B']); // the last one stays
    expect([...toggleSeries(one, 'A', all)]).toEqual([]);
  });

  it('keeps a hover card inside the chart, below a mark near the top, and reads today from the local clock', () => {
    expect(cardPlace(300, 100, 560)).toEqual({ left: 300, top: 90, below: false });
    expect(cardPlace(10, 100, 560).left).toBe(110);
    expect(cardPlace(550, 100, 560).left).toBe(450);
    expect(cardPlace(300, 20, 560)).toEqual({ left: 300, top: 34, below: true });
    expect(todayIso(new Date(2024, 5, 1, 13, 5))).toBe('2024-06-01');
  });

  it('says what a picked mark is, with its marks and facts, and which series a point is in', () => {
    const tasks = [t('Due', '2024-06-10', '', { fact_ids: ['f_a'], disputed: true }), t('Short-list', '2024-07-10', '', { estimated: true, after: 'Due', offset: '30 days', fact_ids: ['f_b'] })];
    const c = { id: 'c', kind: 'bar', title: 'T', unit: 'employees', points: [p('Full-time', 2459, 'Staff')], tasks, dropped: [] } as unknown as Chart;
    expect(detail(c, 't1')).toEqual({ what: 'Short-list', value: 'about 10 Jul 2024 (30 days after Due)', from: 'This date is counted from Due.', estimated: true, disputed: false, fact_ids: ['f_b'] });
    expect(detail(c, 't0')?.disputed).toBe(true);
    expect(detail(c, 'p0')).toMatchObject({ what: 'Staff, Full-time', value: '2,459 employees', from: '', fact_ids: ['f_0123456789'] });
    expect(detail(c, 'p9')).toBeNull();
    expect(seriesOf(c, 'p0')).toBe('Staff');
    expect(seriesOf(c, 't0')).toBeNull();
    expect(seriesOf(c, null)).toBeNull();
  });
});
