// The layout of a chart the chat drew (DECISIONS 9.37): pure functions from the stored chart to what the SVG draws.
// The values are the server's, checked against the facts they cite; nothing here computes a value that is shown as one.
import type { Chart, ChartPoint, ChartTask } from '../api/types';
import { MONTHS, dayText } from './dates';

/** The colours of a chart's series, one after the other (Spectrum's 600 shades). The Developer page's stage bars start from the same ones. */
export const chartColours = ['blue', 'orange', 'green', 'purple', 'seafoam', 'magenta'].map((c) => `var(--spectrum-global-color-${c}-600)`);

// A task is `estimated` when the server counted its date `offset` after the task `after`, as its facts state; it is never the model's date.

/** The x-axis labels and the series, each in the order they first appear. */
export function axes(points: ChartPoint[]): { labels: string[]; series: string[] } {
  return { labels: [...new Set(points.map((p) => p.label))], series: [...new Set(points.map((p) => p.series))] };
}

/** Round ticks from 0 (or the lowest value, when it is below 0) to at least the highest: 0, 500, 1000, ... */
export function ticks(values: number[], count = 5): number[] {
  const lo = Math.min(0, ...values);
  const hi = Math.max(0, ...values);
  if (hi === lo) return [lo, lo + 1];
  const raw = (hi - lo) / count;
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const out: number[] = [];
  for (let v = Math.floor(lo / step) * step; v < hi + step - step / 1e6; v += step) out.push(Number(v.toPrecision(12)));
  return out;
}

const compact = new Intl.NumberFormat('en-GB', { notation: 'compact', maximumFractionDigits: 1 });
const full = new Intl.NumberFormat('en-GB', { maximumFractionDigits: 6 });
export const tickText = (v: number): string => compact.format(v);
export const valueText = (v: number, unit: string): string => `${full.format(v)}${unit ? ` ${unit}` : ''}`;

const DAY = 86_400_000;
const dayOf = (iso: string): number => Date.parse(`${iso}T00:00:00Z`) / DAY;

export interface GanttRow extends ChartTask { from: number; to: number; milestone: boolean }

/** Each task's place on the time line, 0 to 1, and its ticks (at most `maxTicks`): the first day of each month the line
 * crosses, or each Monday when it crosses fewer than two months. `today` (an ISO date) is placed on the line, or null when it
 * falls outside it. */
export function gantt(tasks: ChartTask[], maxTicks = 8, today = ''): { rows: GanttRow[]; months: { at: number; label: string }[]; today: number | null } {
  const days = tasks.flatMap((t) => [dayOf(t.start), dayOf(t.end || t.start)]);
  const first = Math.min(...days);
  const last = Math.max(...days);
  const pad = Math.max(3, Math.round((last - first) * 0.04));
  const lo = first - pad;
  const span = last + pad - lo;
  const at = (day: number) => (day - lo) / span;
  const rows = tasks.map((t) => ({ ...t, from: at(dayOf(t.start)), to: at(dayOf(t.end || t.start)), milestone: !t.end || t.end === t.start }));
  const month = (day: number) => { const d = new Date(day * DAY); return `${MONTHS[d.getUTCMonth()]} ${String(d.getUTCFullYear()).slice(2)}`; };
  const dayMonth = (day: number) => { const d = new Date(day * DAY); return `${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]}`; };
  let all: { at: number; label: string }[] = [];
  const d = new Date(lo * DAY);
  for (let m = new Date(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + 1, 1)); m.getTime() / DAY <= lo + span; m.setUTCMonth(m.getUTCMonth() + 1))
    all.push({ at: at(m.getTime() / DAY), label: month(m.getTime() / DAY) });
  if (all.length < 2) {
    all = [];
    for (let day = Math.ceil(lo) + ((8 - new Date(Math.ceil(lo) * DAY).getUTCDay()) % 7); day <= lo + span; day += 7)
      all.push({ at: at(day), label: dayMonth(day) });
  }
  const every = Math.ceil(all.length / maxTicks);
  const now = today ? at(dayOf(today)) : null;
  return { rows, months: all.filter((_, i) => i % every === 0), today: now !== null && now >= 0 && now <= 1 ? now : null };
}

/** When a task is, as the table and the tooltip say it: "10 May 2024 to 24 May 2024", or "about 10 Jul 2024 (30 days after
 * Proposals due)" for one the server counted. */
export function whenText(t: ChartTask): string {
  if (t.estimated) return `about ${dayText(t.start)} (${t.offset} after ${t.after})`;
  return t.end && t.end !== t.start ? `${dayText(t.start)} to ${dayText(t.end)}` : dayText(t.start);
}

/** The tasks task `i` is counted from, nearest first: the one it follows, the one that one follows, and so on (never a loop). */
export function countedFrom(tasks: ChartTask[], i: number): number[] {
  const out: number[] = [];
  for (let t = tasks[i]; t?.after; ) {
    const j = tasks.findIndex((o) => o.task === t.after);
    if (j < 0 || j === i || out.includes(j)) break;
    out.push(j);
    t = tasks[j];
  }
  return out;
}

/** "This date is counted from Short-list, which is counted from Proposals due." for the tasks `countedFrom` gives, or '' for none. */
export const countedText = (names: string[]): string =>
  names.length ? `This date is counted from ${names.join(', which is counted from ')}.` : '';

/** The series still drawn after a click on the legend entry `s`: it is hidden or shown again, but one always stays shown. */
export function toggleSeries(hidden: ReadonlySet<string>, s: string, all: string[]): Set<string> {
  const next = new Set(hidden);
  if (next.has(s)) next.delete(s);
  else if (all.some((o) => o !== s && !next.has(o))) next.add(s);
  return next;
}

/** Where a hover card sits over a mark at (`x`, `y`) in a chart `width` wide: centred on it but kept inside, above it, or below
 * it when it is near the top. */
export function cardPlace(x: number, y: number, width: number): { left: number; top: number; below: boolean } {
  const half = 110; // a card is at most 220 wide
  const below = y < 40;
  return { left: Math.min(Math.max(x, half), Math.max(half, width - half)), top: below ? y + 14 : y - 10, below };
}

/** Today as an ISO date on this machine's clock. */
export function todayIso(now = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

export interface Detail { what: string; value: string; from: string; estimated: boolean; disputed: boolean; fact_ids: string[] }

/** What the panel says of the mark `key` (`p3`: the fourth point, `t0`: the first task), or null when the chart has no such mark. */
export function detail(c: Chart, key: string): Detail | null {
  const i = Number(key.slice(1));
  const t = key.startsWith('t') ? c.tasks[i] : undefined;
  if (t) return { what: t.task, value: whenText(t), from: countedText(countedFrom(c.tasks, i).map((j) => c.tasks[j].task)), estimated: t.estimated, disputed: t.disputed, fact_ids: t.fact_ids };
  const p = key.startsWith('p') ? c.points[i] : undefined;
  return p ? { what: `${p.series ? `${p.series}, ` : ''}${p.label}`, value: valueText(p.value, c.unit), from: '', estimated: false, disputed: p.disputed, fact_ids: p.fact_ids } : null;
}

/** The series a point mark `key` belongs to, or null for a task mark or none. */
export const seriesOf = (c: Chart, key: string | null): string | null => (key?.startsWith('p') ? c.points[Number(key.slice(1))]?.series ?? null : null);
