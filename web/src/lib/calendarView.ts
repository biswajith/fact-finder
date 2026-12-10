// Calendar events laid into month grids. Dates are calendar dates (`YYYY-MM-DD`), never instants: no time zone is involved anywhere.

/** `end` is the last day of an event over several days (`YYYY-MM-DD`); empty or missing for a single day. */
export interface GridEvent { date: string; end?: string }

interface GridDay<E extends GridEvent> {
  /** `YYYY-MM-DD`. */
  date: string;
  day: number;
  /** False for the leading and trailing days that belong to a neighbouring month. */
  inMonth: boolean;
  events: E[];
}

interface MonthGrid<E extends GridEvent> {
  /** `YYYY-MM`. */
  key: string;
  year: number;
  /** 1 to 12. */
  month: number;
  /** Whole weeks, Monday first. */
  weeks: GridDay<E>[][];
}

const pad = (n: number): string => String(n).padStart(2, '0');
const isLeap = (y: number): boolean => (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0;

export const daysInMonth = (year: number, month: number): number =>
  month === 2 ? (isLeap(year) ? 29 : 28) : [4, 6, 9, 11].includes(month) ? 30 : 31;

/** 0 for Monday to 6 for Sunday (Sakamoto's method). */
function weekdayMonday(year: number, month: number, day: number): number {
  const t = [0, 3, 2, 5, 0, 3, 5, 1, 4, 6, 2, 4];
  const y = month < 3 ? year - 1 : year;
  const sunday0 = (y + Math.floor(y / 4) - Math.floor(y / 100) + Math.floor(y / 400) + t[month - 1] + day) % 7;
  return (sunday0 + 6) % 7;
}

/** The parts of a real calendar date, or null for anything else (a bad format, month 13, 31 June, 29 February in a common year). */
export function parseDate(s: string): { year: number; month: number; day: number } | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s);
  if (!m) return null;
  const year = Number(m[1]);
  const month = Number(m[2]);
  const day = Number(m[3]);
  if (year < 1 || month < 1 || month > 12 || day < 1 || day > daysInMonth(year, month)) return null;
  return { year, month, day };
}

const dateOf = (year: number, month: number, day: number): string => `${String(year).padStart(4, '0')}-${pad(month)}-${pad(day)}`;

/** The days of an event, `YYYY-MM-DD`, first to last: just its date when it has no valid `end` on or after it. */
export function eventDays(e: GridEvent): string[] {
  const p = parseDate(e.date);
  const q = e.end ? parseDate(e.end) : null;
  if (!p) return [];
  if (!q || e.end! <= e.date) return [e.date];
  const days: string[] = [];
  const t = new Date(Date.UTC(p.year, p.month - 1, p.day));
  const stop = Date.UTC(q.year, q.month - 1, q.day);
  for (; t.getTime() <= stop; t.setUTCDate(t.getUTCDate() + 1)) days.push(dateOf(t.getUTCFullYear(), t.getUTCMonth() + 1, t.getUTCDate()));
  return days;
}

/** Every month from the first event's to the last (months with no event included), each as whole Monday-first weeks. An event over several days shows on each of them. Events with no valid date are left out. */
export function monthGrids<E extends GridEvent>(events: E[]): MonthGrid<E>[] {
  const byDate = new Map<string, E[]>();
  let first = Infinity;
  let last = -Infinity;
  for (const e of events) {
    for (const day of eventDays(e)) {
      const p = parseDate(day)!;
      byDate.set(day, [...(byDate.get(day) ?? []), e]);
      const idx = p.year * 12 + p.month - 1;
      first = Math.min(first, idx);
      last = Math.max(last, idx);
    }
  }
  const grids: MonthGrid<E>[] = [];
  for (let idx = first; idx <= last; idx++) grids.push(gridOf(Math.floor(idx / 12), (idx % 12) + 1, byDate));
  return grids;
}

function gridOf<E extends GridEvent>(year: number, month: number, byDate: Map<string, E[]>): MonthGrid<E> {
  const lead = weekdayMonday(year, month, 1);
  const total = daysInMonth(year, month);
  const cells = Math.ceil((lead + total) / 7) * 7;
  const prevIdx = year * 12 + month - 2;
  const prevYear = Math.floor(prevIdx / 12);
  const prevMonth = (prevIdx % 12) + 1;
  const prevDays = daysInMonth(prevYear, prevMonth);
  const nextIdx = year * 12 + month;
  const days: GridDay<E>[] = [];
  for (let i = 0; i < cells; i++) {
    const n = i - lead + 1;
    let date: string;
    let day: number;
    if (n < 1) { day = prevDays + n; date = dateOf(prevYear, prevMonth, day); }
    else if (n > total) { day = n - total; date = dateOf(Math.floor(nextIdx / 12), (nextIdx % 12) + 1, day); }
    else { day = n; date = dateOf(year, month, day); }
    days.push({ date, day, inMonth: n >= 1 && n <= total, events: n >= 1 && n <= total ? byDate.get(date) ?? [] : [] });
  }
  const weeks: GridDay<E>[][] = [];
  for (let i = 0; i < days.length; i += 7) weeks.push(days.slice(i, i + 7));
  return { key: `${String(year).padStart(4, '0')}-${pad(month)}`, year, month, weeks };
}
