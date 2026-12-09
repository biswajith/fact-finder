// A table written for an Overview widget (docs/archive/widget-table-plan.md), drawn from what the server checked and stored: one
// row for each item, each citing its facts, what was checked, and the facts the table was given that no row cites.
import { tableFileUrl, useTable } from '../api/chatQueries';
import type { WrittenTable } from '../api/types';
import { CiteChip } from '../chat/CiteChip';
import { PinActions } from '../chat/PinActions';
import { tableCsv } from '../lib/widgetsView';
import styles from './TableBlock.module.css';

function Checks({ t }: { t: WrittenTable }) {
  const c = t.checks;
  return (
    <span className={styles.checks}>
      <span className={styles.ok}>✓ Checked: every figure is in the facts cited</span>
      <span>{c.rows} {c.rows === 1 ? 'row' : 'rows'} from {c.facts} {c.facts === 1 ? 'fact' : 'facts'}</span>
      {c.dropped > 0 && <span>{c.dropped} {c.dropped === 1 ? 'row' : 'rows'} left out: a figure was not in its facts</span>}
    </span>
  );
}

/** The facts the table was given that no row cites: what "all" left out. */
function Uncovered({ bid, t }: { bid: string; t: WrittenTable }) {
  if (t.uncovered.length === 0) return null;
  const n = t.uncovered.length;
  return (
    <details className={styles.uncovered}>
      <summary>{n} {n === 1 ? 'fact is' : 'facts are'} in no row</summary>
      <ul aria-label="Facts in no row">{t.uncovered.map((f) => <li key={f.fact_id}>{f.text} <CiteChip bid={bid} id={f.fact_id} /></li>)}</ul>
    </details>
  );
}

/** The table `tableId` of the bid. On an Overview card (`inCard`) the card says what was checked and copies it; `pinnable` in
 * the chat, where it can be pinned to the Overview. */
export function TableBlock({ bid, tableId, inCard = false, pinnable = false }: { bid: string; tableId: string; inCard?: boolean; pinnable?: boolean }) {
  const q = useTable(bid, tableId);
  if (q.isPending) return <p className={styles.muted}>Loading the table…</p>;
  if (!q.data) return <p className={styles.muted}>This table is not available.</p>;
  const t = q.data;
  return (
    <article className={styles.block} aria-label={`Table: ${t.title}`}>
      <div className={styles.scroll}>
        <table className={styles.table} aria-label={t.title}>
          <thead><tr>{t.columns.map((c) => <th key={c} scope="col">{c}</th>)}<th scope="col">Source</th></tr></thead>
          <tbody>
            {t.rows.map((r) => (
              <tr key={r.fact_ids.join(' ')}>
                {r.cells.map((c, i) => <td key={i}>{c}</td>)}
                <td className={styles.cites}>{r.fact_ids.map((id) => <CiteChip key={id} bid={bid} id={id} />)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Uncovered bid={bid} t={t} />
      {!inCard && <footer className={styles.foot}>
        <Checks t={t} />
        <button type="button" className={styles.copy} onClick={() => void navigator.clipboard.writeText(tableCsv(t.columns, t.rows.map((r) => r.cells)))}>
          Copy as CSV
        </button>
        <a className={styles.download} href={tableFileUrl(bid, t.id)} download>Download CSV</a>
      </footer>}
      {pinnable && <p className={styles.pin}><PinActions bid={bid} stored={{ table_id: t.id }} /></p>}
    </article>
  );
}
