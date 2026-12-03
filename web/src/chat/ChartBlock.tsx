// A chart the chat drew (DECISIONS 1.19), from what the server checked and stored, never from the model's own text: only
// values the facts they cite hold are drawn. Under it, every value with its sources, and what could not be drawn and why.
import { useEffect, useRef, useState } from 'react';
import { useChart } from '../api/chatQueries';
import type { Chart } from '../api/types';
import { Chip } from '../ui/Chip';
import { axes, gantt, tickText, ticks, valueAt, valueText, whenText } from '../lib/chartView';
import { CiteChip } from './CiteChip';
import { PinActions } from './PinActions';
import styles from './ChartBlock.module.css';

const COLOURS = ['blue', 'orange', 'green', 'purple', 'seafoam', 'magenta'].map((c) => `var(--spectrum-global-color-${c}-600)`);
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

/** Line and bar: labels along the bottom, round ticks up the side, one colour a series. */
function XY({ c, W }: { c: Chart; W: number }) {
  const points = c.points;
  const { labels, series } = axes(points);
  const ys = ticks(points.map((p) => p.value));
  const [left, right, top, bottom, h] = [48, 12, 12, 40, 240];
  const band = (W - left - right) / labels.length;
  const y = (v: number) => top + (h - top - bottom) * (1 - (v - ys[0]) / (ys[ys.length - 1] - ys[0]));
  const x = (i: number) => left + band * (i + 0.5);
  const barW = Math.min(36, (band * 0.7) / series.length);
  return (
    <svg viewBox={`0 0 ${W} ${h}`} className={styles.svg} role="img" aria-label={`${c.kind} chart: ${c.title}`}>
      {ys.map((v) => (
        <g key={v} className={styles.grid}>
          <line x1={left} x2={W - right} y1={y(v)} y2={y(v)} />
          <text x={left - 6} y={y(v)} dy="0.32em" textAnchor="end">{tickText(v)}</text>
        </g>
      ))}
      {labels.map((l, i) => <text key={l} className={styles.tick} x={x(i)} y={h - bottom + 16} textAnchor="middle">{clip(l, Math.max(4, Math.floor(band / 7)))}<title>{l}</title></text>)}
      {series.map((s, si) => {
        const colour = COLOURS[si % COLOURS.length];
        const at = labels.map((l, i) => ({ l, i, v: valueAt(points, s, l) })).filter((p): p is { l: string; i: number; v: number } => p.v !== null);
        const name = (l: string, v: number) => `${s ? `${s}, ` : ''}${l}: ${valueText(v, c.unit)}`;
        if (c.kind === 'bar')
          return at.map(({ l, i, v }) => (
            <rect key={`${s}${l}`} x={x(i) - (barW * series.length) / 2 + barW * si} width={barW - 2} y={Math.min(y(v), y(0))}
              height={Math.abs(y(0) - y(v))} fill={colour}><title>{name(l, v)}</title></rect>
          ));
        return (
          <g key={s} stroke={colour} fill={colour}>
            <polyline fill="none" strokeWidth={2} points={at.map(({ i, v }) => `${x(i)},${y(v)}`).join(' ')} />
            {at.map(({ l, i, v }) => <circle key={l} cx={x(i)} cy={y(v)} r={4}><title>{name(l, v)}</title></circle>)}
          </g>
        );
      })}
    </svg>
  );
}

/** Gantt: one row a task, its bar from start to end on a shared time line; a task with no end is a milestone. */
function Gantt({ c, W }: { c: Chart; W: number }) {
  const { rows, months } = gantt(c.tasks, Math.max(2, Math.floor(W / 90)));
  const [label, top, rowH] = [Math.min(150, Math.round(W * 0.32)), 24, 28];
  const h = top + rows.length * rowH + 6;
  const x = (at: number) => label + (W - label - 8) * at;
  return (
    <svg viewBox={`0 0 ${W} ${h}`} className={styles.svg} role="img" aria-label={`Gantt chart: ${c.title}`}>
      {months.map((m) => (
        <g key={m.label} className={styles.grid}>
          <line x1={x(m.at)} x2={x(m.at)} y1={top - 4} y2={h} />
          <text x={x(m.at) + 3} y={top - 10}>{m.label}</text>
        </g>
      ))}
      {rows.map((r, i) => {
        const mid = top + i * rowH + rowH / 2;
        const when = `${whenText(r)}${r.disputed ? ', disputed' : ''}`;
        const colour = r.disputed ? BAD : r.milestone ? COLOURS[1] : COLOURS[0];
        return (
          <g key={`${r.task}${i}`}>
            <text className={styles.task} x={0} y={mid} dy="0.32em">{clip(r.task, Math.floor(label / 7))}<title>{r.task}</title></text>
            {r.milestone
              ? <path d={`M${x(r.from)},${mid - 7} l7,7 l-7,7 l-7,-7 z`} fill={r.estimated ? 'none' : colour} stroke={colour} strokeWidth={2}
                  strokeDasharray={r.estimated ? '3 2' : undefined}><title>{`${r.task}: ${when}`}</title></path>
              : <rect x={x(r.from)} width={Math.max(3, x(r.to) - x(r.from))} y={mid - 8} height={16} rx={3} fill={colour}><title>{`${r.task}: ${when}`}</title></rect>}
          </g>
        );
      })}
    </svg>
  );
}

function Legend({ series }: { series: string[] }) {
  if (series.length < 2) return null;
  return (
    <ul className={styles.legend} aria-label="Series">
      {series.map((s, i) => <li key={s}><svg className={styles.swatch} viewBox="0 0 10 10" aria-hidden><rect width={10} height={10} rx={2} fill={COLOURS[i % COLOURS.length]} /></svg>{s}</li>)}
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

/** Every value drawn, with the facts it comes from. */
function Values({ bid, c }: { bid: string; c: Chart }) {
  const gantt = c.kind === 'gantt';
  const multi = new Set(c.points.map((p) => p.series)).size > 1;
  return (
    <details className={styles.values}>
      <summary>Values and sources</summary>
      <table>
        <thead><tr>{gantt ? <><th>Task</th><th>When</th></> : <>{multi && <th>Series</th>}<th>Label</th><th>Value</th></>}<th>Source</th></tr></thead>
        <tbody>
          {gantt
            ? c.tasks.map((t, i) => <tr key={i}><td>{t.task}</td><td>{whenText(t)}<Marks estimated={t.estimated} disputed={t.disputed} /></td><td>{t.fact_ids.map((id) => <CiteChip key={id} bid={bid} id={id} />)}</td></tr>)
            : c.points.map((p, i) => <tr key={i}>{multi && <td>{p.series}</td>}<td>{p.label}</td><td>{valueText(p.value, c.unit)}<Marks disputed={p.disputed} /></td><td>{p.fact_ids.map((id) => <CiteChip key={id} bid={bid} id={id} />)}</td></tr>)}
        </tbody>
      </table>
    </details>
  );
}

/** The chart `chartId` of the bid; `pinnable` in the chat, where it can be pinned to the Overview. */
export function ChartBlock({ bid, chartId, pinnable = false }: { bid: string; chartId: string; pinnable?: boolean }) {
  const q = useChart(bid, chartId);
  if (q.isPending) return <p className={styles.muted}>Loading the chart…</p>;
  if (!q.data) return <p className={styles.muted}>This chart is not available.</p>;
  return <Drawn bid={bid} c={q.data} pinnable={pinnable} />;
}

function Drawn({ bid, c, pinnable }: { bid: string; c: Chart; pinnable: boolean }) {
  const [ref, W] = useWidth();
  return (
    <figure className={styles.chart} aria-label={`Chart: ${c.title}`}>
      <figcaption className={styles.title}>{c.title}{c.unit && c.kind !== 'gantt' ? <span className={styles.unit}> ({c.unit})</span> : null}</figcaption>
      <div ref={ref}>{c.kind === 'gantt' ? <Gantt c={c} W={W} /> : <XY c={c} W={W} />}</div>
      {c.kind !== 'gantt' && <Legend series={axes(c.points).series} />}
      {c.tasks.some((t) => t.estimated) && <p className={styles.note}>A dashed diamond is estimated: its date is counted from the time its fact gives after another task.</p>}
      <Values bid={bid} c={c} />
      {c.dropped.length > 0 && (
        <details className={styles.dropped}>
          <summary>{c.dropped.length} value{c.dropped.length > 1 ? 's' : ''} not drawn: not found in the facts cited</summary>
          <ul>{c.dropped.map((d) => <li key={d}>{d}</li>)}</ul>
        </details>
      )}
      {pinnable && <p className={styles.pin}><PinActions bid={bid} stored={{ chart_id: c.id }} /></p>}
    </figure>
  );
}
