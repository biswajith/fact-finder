// The top of the run screen: the steps as a track, and the ring of items placed with what was read beside it.
import type { BuildCounts } from '../lib/outlineBuild';
import { readStats, type Ring, type Track } from '../lib/outlineRun';
import { Spin } from './Beats';
import page from './outline.module.css';
import styles from './runview.module.css';

const SR: Record<string, string> = { done: ', done', current: ', now', ahead: ', next' };

/** The steps as a row: a tick when done, a ring on the current one with one line under it. */
export function StepTrack({ track }: { track: Track }) {
  return (
    <ol className={styles.track} aria-label="Steps">
      {track.steps.map((s, i) => (
        <li key={s.name} className={styles.step} data-state={s.state} aria-current={s.state === 'current' ? 'step' : undefined}>
          <span className={styles.node} aria-hidden="true">{s.state === 'done' ? '✓' : s.state === 'current' ? <Spin /> : i + 1}</span>
          <b>{s.name}</b>
          <span className={styles.sr}>{SR[s.state]}</span>
          {s.line && <span className={`${styles.stepLine} ${page.clamp}`}>{s.line}</span>}
        </li>
      ))}
    </ol>
  );
}

const R = 52;
const C = 2 * Math.PI * R;

/** Items placed out of all items as a ring, with the counts that were read beside it. */
export function PlacedRing({ ring, counts }: { ring: Ring; counts: BuildCounts | null | undefined }) {
  const stats = readStats(counts);
  return (
    <div className={styles.head}>
      <div className={styles.ringWrap} role="progressbar" aria-label="Items placed" aria-valuemin={0} aria-valuemax={ring.total} aria-valuenow={ring.done} aria-valuetext={`${ring.done} of ${ring.total} items placed`}>
        <svg viewBox="0 0 120 120" className={styles.ring} aria-hidden="true">
          <circle cx="60" cy="60" r={R} className={styles.ringBg} />
          <circle cx="60" cy="60" r={R} className={styles.ringFg} strokeDasharray={C} strokeDashoffset={C * (1 - ring.pct / 100)} transform="rotate(-90 60 60)" />
        </svg>
        <div className={styles.ringText}><b>{ring.done}</b><span>of {ring.total} items placed</span></div>
      </div>
      {stats.length > 0 && (
        <ul className={styles.stats} aria-label="What I read">
          {stats.map((s) => <li key={s.name}><b>{s.n}</b><span>{s.name}</span></li>)}
        </ul>
      )}
    </div>
  );
}
