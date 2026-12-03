import { describe, expect, it } from 'vitest';
import type { ChartPoint, ChartTask } from '../api/types';
import { axes, gantt, ticks, valueAt, whenText } from './chartView';

const p = (label: string, value: number, series = ''): ChartPoint => ({ label, value, series, fact_ids: ['f_0123456789'], disputed: false });
const t = (task: string, start: string, end: string, extra: Partial<ChartTask> = {}): ChartTask =>
  ({ task, start, end, fact_ids: [], estimated: false, after: '', offset: '', disputed: false, ...extra });

describe('chartView', () => {
  it('keeps labels and series in the order they first appear, and finds a value or none', () => {
    const points = [p('2026', 2, 'B'), p('2025', 1, 'A'), p('2026', 3, 'A')];
    expect(axes(points)).toEqual({ labels: ['2026', '2025'], series: ['B', 'A'] });
    expect(valueAt(points, 'A', '2026')).toBe(3);
    expect(valueAt(points, 'B', '2025')).toBeNull();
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
});
