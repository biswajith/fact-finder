// Lays dated events out as month grids. Pure and without time zones: a date is the calendar date `YYYY-MM-DD`, read as written.
import { MONTHS } from './dates';

export interface GridDay<T> { date: string; day: number; inMonth: boolean; events: T[] }
export interface MonthGrid<T> { key: string; label: string; weeks: GridDay<T>[][] }

const pad = (n: number): string => String(n).padStart(2, '0');
const isoOf = (y: number, m: number, d: number): string => `${y}-${pad(m)}-${pad(d)}`;
const daysIn = (y: number, m: number): number => new Date(Date.UTC(y, m, 0)).getUTCDate();
/** 0 for Monday … 6 for Sunday. */
const weekdayOf = (y: number, m: number, d: number): number => (new Date(Date.UTC(y, m - 1, d)).getUTCDay() + 6) % 7;
const validDate = (s: string): boolean => /^\d{4}-\d{2}-\d{2}$/.test(s) && Number(s.slice(5, 7)) >= 1 && Number(s.slice(5, 7)) <= 12
  && Number(s.slice(8, 10)) >= 1 && Number(s.slice(8, 10)) <= daysIn(Number(s.slice(0, 4)), Number(s.slice(5, 7)));

/** One month as weeks starting Monday; days of the neighbouring months that fill the first and last week have `inMonth` false. */
export function monthGrid<T extends { date: string }>(year: number, month: number, events: T[]): MonthGrid<T> {
  const byDay = new Map<string, T[]>();
  for (const e of events) byDay.set(e.date, [...(byDay.get(e.date) ?? []), e]);
  const lead = weekdayOf(year, month, 1);
  const total = Math.ceil((lead + daysIn(year, month)) / 7) * 7;
  const days: GridDay<T>[] = [];
  for (let i = 0; i < total; i++) {
    const d = new Date(Date.UTC(year, month - 1, 1 - lead + i));
    const date = isoOf(d.getUTCFullYear(), d.getUTCMonth() + 1, d.getUTCDate());
    days.push({ date, day: d.getUTCDate(), inMonth: d.getUTCMonth() === month - 1, events: byDay.get(date) ?? [] });
  }
  const weeks: GridDay<T>[][] = [];
  for (let i = 0; i < days.length; i += 7) weeks.push(days.slice(i, i + 7));
  return { key: `${year}-${pad(month)}`, label: `${MONTHS[month - 1]} ${year}`, weeks };
}

/** A grid for every month from the first event's to the last event's, empty months between included. Events without a valid date are left out. */
export function monthGrids<T extends { date: string }>(events: T[]): MonthGrid<T>[] {
  const dated = events.filter((e) => validDate(e.date));
  if (dated.length === 0) return [];
  const months = dated.map((e) => Number(e.date.slice(0, 4)) * 12 + Number(e.date.slice(5, 7)) - 1);
  const grids: MonthGrid<T>[] = [];
  for (let n = Math.min(...months); n <= Math.max(...months); n++) {
    const y = Math.floor(n / 12);
    const m = (n % 12) + 1;
    grids.push(monthGrid(y, m, dated.filter((e) => e.date.startsWith(`${y}-${pad(m)}-`))));
  }
  return grids;
}
