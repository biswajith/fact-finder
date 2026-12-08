import { Link } from 'react-router';
import type { Value } from '../api/types';
import { factsLink, labelOf } from '../lib/factsView';
import { earlierWords, hasOpenValueConflict, reviewLink, whyWords, worthALook } from '../lib/valuesView';
import { Chip, LevelChip, StatusChip } from '../ui/Chip';
import { SetValueButton } from './SetValueDialog';
import styles from './ValuesPage.module.css';

/** The value's status; a value under review links to the team conflict it waits on. */
function Status({ v, bid }: { v: Value; bid: string }) {
  const review = reviewLink(bid, v);
  if (!review) return <StatusChip status={v.status} />;
  return <Link to={review} className={styles.badge} aria-label="Under review: open its conflict"><StatusChip status={v.status} /></Link>;
}

/** The values the key had before, oldest first, each with who set it, when, why, and the document that retired it. */
function History({ v }: { v: Value }) {
  if (v.earlier.length === 0) return null;
  return (
    <ul className={styles.history} aria-label="Earlier values">
      {v.earlier.map((e, i) => <li key={i}><del>{e.value}</del> <span className={styles.reason}>{earlierWords(e)}</span></li>)}
    </ul>
  );
}

function Current({ v, bid }: { v: Value; bid: string }) {
  return (
    <div className={styles.current}>
      {v.value && <span className={styles.value}>{v.value}</span>}
      <span className={styles.flags}>
        <Status v={v} bid={bid} />
        {hasOpenValueConflict(v) && v.conflict && <Link to={`/bids/${bid}/conflicts?id=${encodeURIComponent(v.conflict.id)}`} className={styles.badge}><Chip tone="bad">Conflict</Chip></Link>}
      </span>
      {v.reason && <span className={styles.reason}>{v.reason}</span>}
      <History v={v} />
    </div>
  );
}

function Source({ v, bid, labels }: { v: Value; bid: string; labels: Map<number, string> }) {
  const [top] = v.sources;
  if (!top) return <div className={styles.source}><span className={styles.dim}>No source</span></div>;
  const more = v.sources.length - 1;
  return (
    <div className={styles.source}>
      <span className={styles.docLine}><LevelChip level={top.level} /> <span className={styles.docName}>{labelOf(labels, top.doc_no)}</span></span>
      <Link to={factsLink(bid, { fact: top.fact_id })} className={styles.quote}>{top.text}</Link>
      {more > 0 && <span className={styles.dim}>and {more} more {more === 1 ? 'source' : 'sources'}</span>}
    </div>
  );
}

/** One key: its current value, where it comes from, the other values stated for it, and a way to set it. */
export function ValueRow({ v, bid, labels }: { v: Value; bid: string; labels: Map<number, string> }) {
  return (
    <div className={styles.row} role="row" aria-label={`${v.thing}: ${v.attribute}`}>
      <div className={styles.attr}><span className={styles.attrName}>{v.attribute}</span><code className={styles.key}>{v.key}</code></div>
      <Current v={v} bid={bid} />
      <Source v={v} bid={bid} labels={labels} />
      <div className={styles.others}>
        {v.other.length === 0 ? <span className={styles.dim}>None</span> : v.other.map((o, i) => (
          <span key={i} className={styles.other}><span>{String(o.value)}</span> <Chip tone={worthALook(o.why) ? 'warn' : 'neutral'}>{whyWords(o.why)}</Chip></span>
        ))}
      </div>
      <div className={styles.act}><SetValueButton v={v} bid={bid} /></div>
    </div>
  );
}
