// A chart the chat drew (DECISIONS 1.18), from what the server checked and stored, never from the model's own text: only
// values the facts they cite hold are drawn. Under it, every value with its sources, and what could not be drawn and why.
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import type { KeyboardEvent } from 'react';
import { useChart } from '../api/chatQueries';
import type { Chart } from '../api/types';
import { Chip } from '../ui/Chip';
import { axes, cardPlace, chartColours, countedFrom, detail, gantt, seriesOf, tickText, ticks, toggleSeries, todayIso, valueText, whenText } from '../lib/chartView';
import { CiteChip } from './CiteChip';
import { PinActions } from './PinActions';
import styles from './ChartBlock.module.css';

const BAD = 'var(--bad)';
const clip = (s: string, n: number) => (s.length > n ? `${s.slice(0, n - 1)}…` : s);

/** The width the chart has, so its SVG is drawn at that size and its text stays readable in a narrow chat. */
function useWidth(): [React.RefObject<HTMLDivElement | null>, number] {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(560);
  useEffect(() => {
    const el = ref.current;
    if (!el) return undefined;
    const seen = new ResizeObserver(([e]) => setWidth(Math.max(240, Math.round(e.contentRect.width))));
    seen.observe(el);
    return () => seen.disconnect();
  }, []);
  return [ref, width];
}

/** What the marks of a chart share: the one picked (its panel is open), the one the pointer or focus is on with its card, and
 * how to set them. A mark is a key, `p3` for the fourth point or `t0` for the first task. */
interface Marks {
  picked: string | null;
  hot: { key: string; x: number; y: number; text: string } | null;
  pick: (key: string) => void;
  light: (on: { key: string; x: number; y: number; text: string } | null) => void;
}

/** A mark's props: a button in the tab order (Enter or Space picks it, as a click does), named by `text`, with a card at (`x`, `y`). */
function mark(m: Marks, key: string, text: string, x: number, y: number) {
  const on = { key, x, y, text };
  return {
    role: 'button' as const, tabIndex: 0, 'aria-label': text, 'aria-pressed': m.picked === key,
    className: `${styles.mark}${m.picked === key ? ` ${styles.picked}` : ''}`,
    onClick: () => m.pick(key),
    onKeyDown: (e: KeyboardEvent) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); m.pick(key); } },
    onMouseEnter: () => m.light(on), onMouseLeave: () => m.light(null), onFocus: () => m.light(on), onBlur: () => m.light(null),
  };
}

/** Line and bar: labels along the bottom, round ticks up the side, one colour a series. */
function XY({ c, W, m, hidden }: { c: Chart; W: number; m: Marks; hidden: ReadonlySet<string> }) {
  const points = c.points;
  const { labels, series } = axes(points);
  const ys = ticks(points.map((p) => p.value));
  const [left, right, top, bottom, h] = [48, 12, 12, 40, 240];
  const band = (W - left - right) / labels.length;
  const y = (v: number) => top + (h - top - bottom) * (1 - (v - ys[0]) / (ys[ys.length - 1] - ys[0]));
  const x = (i: number) => left + band * (i + 0.5);
  const barW = Math.min(36, (band * 0.7) / series.length);
  return (
    <svg viewBox={`0 0 ${W} ${h}`} className={styles.svg} role="group" aria-label={`${c.kind} chart: ${c.title}`}>
      {ys.map((v) => (
        <g key={v} className={styles.grid}>
          <line x1={left} x2={W - right} y1={y(v)} y2={y(v)} />
          <text x={left - 6} y={y(v)} dy="0.32em" textAnchor="end">{tickText(v)}</text>
        </g>
      ))}
      {labels.map((l, i) => <text key={l} className={styles.tick} x={x(i)} y={h - bottom + 16} textAnchor="middle">{clip(l, Math.max(4, Math.floor(band / 7)))}</text>)}
      {series.map((s, si) => {
        if (hidden.has(s)) return null;
        const colour = chartColours[si % chartColours.length];
        const at = labels.flatMap((l, i) => {
          const pi = points.findIndex((p) => p.series === s && p.label === l);
          return pi < 0 ? [] : [{ l, i, v: points[pi].value, key: `p${pi}` }];
        });
        const name = (l: string, v: number) => `${s ? `${s}, ` : ''}${l}: ${valueText(v, c.unit)}`;
        if (c.kind === 'bar')
          return at.map(({ l, i, v, key }) => {
            const bx = x(i) - (barW * series.length) / 2 + barW * si;
            return <rect key={key} {...mark(m, key, name(l, v), bx + barW / 2, Math.min(y(v), y(0)))} x={bx} width={barW - 2} y={Math.min(y(v), y(0))}
              height={Math.abs(y(0) - y(v))} fill={colour} />;
          });
        return (
          <g key={s} stroke={colour} fill={colour}>
            <polyline fill="none" strokeWidth={2} points={at.map(({ i, v }) => `${x(i)},${y(v)}`).join(' ')} />
            {at.map(({ l, i, v, key }) => <circle key={key} {...mark(m, key, name(l, v), x(i), y(v))} cx={x(i)} cy={y(v)} r={5} />)}
          </g>
        );
      })}
    </svg>
  );
}

/** Gantt: one row a task, its bar from start to end on a shared time line; a task with no end is a milestone. The tasks the
 * picked or pointed-at one is counted from are marked, and a line shows today when it is inside the time line. */
function Gantt({ c, W, m }: { c: Chart; W: number; m: Marks }) {
  const { rows, months, today } = gantt(c.tasks, Math.max(2, Math.floor(W / 90)), todayIso());
  const [label, top, rowH] = [Math.min(150, Math.round(W * 0.32)), 24, 28];
  const h = top + rows.length * rowH + 6 + (today === null ? 0 : 12);
  const x = (at: number) => label + (W - label - 8) * at;
  const index = (key: string | null) => (key?.startsWith('t') ? Number(key.slice(1)) : -1);
  const sources = new Set([index(m.picked), index(m.hot?.key ?? null)].flatMap((i) => (i < 0 ? [] : countedFrom(c.tasks, i))));
  return (
    <svg viewBox={`0 0 ${W} ${h}`} className={styles.svg} role="group" aria-label={`Gantt chart: ${c.title}`}>
      {months.map((mo) => (
        <g key={mo.label} className={styles.grid}>
          <line x1={x(mo.at)} x2={x(mo.at)} y1={top - 4} y2={h} />
          <text x={x(mo.at) + 3} y={top - 10}>{mo.label}</text>
        </g>
      ))}
      {today !== null && (
        <g className={styles.today}>
          <line x1={x(today)} x2={x(today)} y1={top - 4} y2={h - 12} />
          <text x={x(today)} y={h - 2} textAnchor="middle">Today</text>
        </g>
      )}
      {rows.map((r, i) => {
        const mid = top + i * rowH + rowH / 2;
        const when = `${whenText(r)}${r.disputed ? ', disputed' : ''}`;
        const colour = r.disputed ? BAD : r.milestone ? chartColours[1] : chartColours[0];
        const key = `t${i}`;
        const source = sources.has(i);
        const props = { ...mark(m, key, `${r.task}: ${when}`, r.milestone ? x(r.from) : (x(r.from) + x(r.to)) / 2, mid - 8), 'data-counted-from': source || undefined };
        return (
          <g key={key}>
            {source && <rect className={styles.band} x={0} y={top + i * rowH} width={W} height={rowH} />}
            <text className={styles.task} x={0} y={mid} dy="0.32em">{clip(r.task, Math.floor(label / 7))}</text>
            {r.milestone
              ? <path {...props} d={`M${x(r.from)},${mid - 7} l7,7 l-7,7 l-7,-7 z`} fill={r.estimated ? 'none' : colour} stroke={colour} strokeWidth={2}
                  strokeDasharray={r.estimated ? '3 2' : undefined} />
              : <rect {...props} x={x(r.from)} width={Math.max(3, x(r.to) - x(r.from))} y={mid - 8} height={16} rx={3} fill={colour} />}
          </g>
        );
      })}
    </svg>
  );
}

/** One series: a plain list. Several: each entry hides or shows its series, the axes staying as they are. */
function Legend({ series, hidden, toggle }: { series: string[]; hidden: ReadonlySet<string>; toggle: (s: string) => void }) {
  if (series.length < 2) return null;
  return (
    <ul className={styles.legend} aria-label="Series">
      {series.map((s, i) => (
        <li key={s}>
          <button type="button" className={styles.toggle} aria-pressed={!hidden.has(s)} onClick={() => toggle(s)}>
            <svg className={styles.swatch} viewBox="0 0 10 10" aria-hidden><rect width={10} height={10} rx={2} fill={chartColours[i % chartColours.length]} /></svg>{s}
          </button>
        </li>
      ))}
    </ul>
  );
}

/** A value counted by the server, or resting on a fact in an open conflict, says so where it is listed. */
function Marks({ estimated, disputed }: { estimated?: boolean; disputed?: boolean }) {
  return (
    <>
      {estimated && <> <Chip tone="info" title="Counted from the time its fact gives after another task">Estimated</Chip></>}
      {disputed && <> <Chip tone="bad" title="A fact it cites is in an open conflict">Disputed</Chip></>}
    </>
  );
}

/** Every value drawn, with the facts it comes from; the row of the picked mark is marked, and the table opens when one is picked. */
function Values({ bid, c, picked, open, setOpen }: { bid: string; c: Chart; picked: string | null; open: boolean; setOpen: (open: boolean) => void }) {
  const gantt = c.kind === 'gantt';
  const multi = new Set(c.points.map((p) => p.series)).size > 1;
  const now = (key: string) => (picked === key ? { 'aria-current': true as const, className: styles.row } : {});
  return (
    <details className={styles.values} open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Values and sources</summary>
      <table>
        <thead><tr>{gantt ? <><th>Task</th><th>When</th></> : <>{multi && <th>Series</th>}<th>Label</th><th>Value</th></>}<th>Source</th></tr></thead>
        <tbody>
          {gantt
            ? c.tasks.map((t, i) => <tr key={i} {...now(`t${i}`)}><td>{t.task}</td><td>{whenText(t)}<Marks estimated={t.estimated} disputed={t.disputed} /></td><td>{t.fact_ids.map((id) => <CiteChip key={id} bid={bid} id={id} />)}</td></tr>)
            : c.points.map((p, i) => <tr key={i} {...now(`p${i}`)}>{multi && <td>{p.series}</td>}<td>{p.label}</td><td>{valueText(p.value, c.unit)}<Marks disputed={p.disputed} /></td><td>{p.fact_ids.map((id) => <CiteChip key={id} bid={bid} id={id} />)}</td></tr>)}
        </tbody>
      </table>
    </details>
  );
}

/** The small panel under the chart for the picked mark: what it says, how it is marked, and the facts it came from. */
function Picked({ bid, c, picked, close }: { bid: string; c: Chart; picked: string; close: () => void }) {
  const d = detail(c, picked);
  if (!d) return null;
  return (
    <section className={styles.panel} aria-label="Where this came from">
      <button type="button" className={styles.close} aria-label="Close" onClick={close}>×</button>
      <p><strong>{d.what}</strong>: {d.value}<Marks estimated={d.estimated} disputed={d.disputed} /></p>
      {d.from && <p className={styles.from}>{d.from}</p>}
      <p>{d.fact_ids.map((id) => <CiteChip key={id} bid={bid} id={id} />)}</p>
    </section>
  );
}

/** The instant card by the mark the pointer or focus is on, kept inside the chart. */
function HoverCard({ hot, W }: { hot: NonNullable<Marks['hot']>; W: number }) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const at = cardPlace(hot.x, hot.y, W);
    ref.current?.style.setProperty('left', `${at.left}px`);
    ref.current?.style.setProperty('top', `${at.top}px`);
    ref.current?.style.setProperty('transform', at.below ? 'translateX(-50%)' : 'translate(-50%, -100%)');
  }, [hot, W]);
  return <div ref={ref} role="tooltip" className={styles.card}>{hot.text}</div>;
}

/** Which mark is picked or lit, whether the table is open, and which series are hidden. */
function useMarks(c: Chart) {
  const [picked, setPicked] = useState<string | null>(null);
  const [hot, light] = useState<Marks['hot']>(null);
  const [open, setOpen] = useState(false);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const pick = (key: string) => { setPicked(picked === key ? null : key); setOpen(open || picked !== key); };
  const toggle = (s: string) => {
    const next = toggleSeries(hidden, s, axes(c.points).series);
    setHidden(next);
    if (next.has(seriesOf(c, picked) ?? '')) setPicked(null);
    if (next.has(seriesOf(c, hot?.key ?? null) ?? '')) light(null);
  };
  return { m: { picked, hot, light, pick } as Marks, setPicked, open, setOpen, hidden, toggle };
}

/** The chart `chartId` of the bid; `pinnable` in the chat, where it can be pinned to the Overview. */
export function ChartBlock({ bid, chartId, pinnable = false }: { bid: string; chartId: string; pinnable?: boolean }) {
  const q = useChart(bid, chartId);
  if (q.isPending) return <p className={styles.muted}>Loading the chart…</p>;
  if (!q.data) return <p className={styles.muted}>This chart is not available.</p>;
  return <Drawn bid={bid} c={q.data} pinnable={pinnable} />;
}

function Dropped({ dropped }: { dropped: string[] }) {
  if (dropped.length === 0) return null;
  return (
    <details className={styles.dropped}>
      <summary>{dropped.length} value{dropped.length > 1 ? 's' : ''} not drawn: not found in the facts cited</summary>
      <ul>{dropped.map((d) => <li key={d}>{d}</li>)}</ul>
    </details>
  );
}

function Drawn({ bid, c, pinnable }: { bid: string; c: Chart; pinnable: boolean }) {
  const [ref, W] = useWidth();
  const { m, setPicked, open, setOpen, hidden, toggle } = useMarks(c);
  return (
    <figure className={styles.chart} aria-label={`Chart: ${c.title}`} onKeyDown={(e) => { if (e.key === 'Escape') setPicked(null); }}>
      <figcaption className={styles.title}>{c.title}{c.unit && c.kind !== 'gantt' ? <span className={styles.unit}> ({c.unit})</span> : null}</figcaption>
      <div ref={ref} className={styles.plot}>
        {c.kind === 'gantt' ? <Gantt c={c} W={W} m={m} /> : <XY c={c} W={W} m={m} hidden={hidden} />}
        {m.hot && <HoverCard hot={m.hot} W={W} />}
      </div>
      {c.kind !== 'gantt' && <Legend series={axes(c.points).series} hidden={hidden} toggle={toggle} />}
      {m.picked && <Picked bid={bid} c={c} picked={m.picked} close={() => setPicked(null)} />}
      {c.tasks.some((t) => t.estimated) && <p className={styles.note}>A dashed diamond is estimated: its date is counted from the time its fact gives after another task.</p>}
      <Values bid={bid} c={c} picked={m.picked} open={open} setOpen={setOpen} />
      <Dropped dropped={c.dropped} />
      {pinnable && <p className={styles.pin}><PinActions bid={bid} stored={{ chart_id: c.id }} /></p>}
    </figure>
  );
}
