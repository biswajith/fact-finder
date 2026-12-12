// The strip above the Plan table while the outline is made: the steps (done ticked, the current one bold), one line on what is happening
// with its live count, and a bar. It replaces the summary line until the outline is ready. What it says is worked out in lib/outlineStrip.ts.
import { InlineError } from '../ui/InlineError';
import { stripOf } from '../lib/outlineStrip';
import { Spin } from './Beats';
import type { Run } from './useLiveOutline';
import styles from './plan.module.css';

/** What a run is, for the rows and the strip: a full make has steps; a make with no stored outline is one before its first step is said. */
export function shapeOf(run: Run, fresh: boolean): { full: boolean; phase: Run['facts']['phase'] } {
  return { full: run.facts.full || (fresh && run.progress.before.lines.length === 0), phase: run.facts.phase };
}

const WORD = { done: ', done', current: ', now', ahead: ', next' };

export function PlanStrip({ run, fresh }: { run: Run; fresh: boolean }) {
  const shape = shapeOf(run, fresh);
  const strip = stripOf({
    ...shape, changeAt: run.progress.before.lines.some((l) => /^Putting/.test(l)) ? 1 : 0, draft: run.draft, said: run.step, current: run.current, asking: run.asking.length,
  });
  return (
    <section className={styles.strip} aria-label="Making the outline">
      <ol className={styles.steps} aria-label="Steps">
        {strip.steps.map((s, i) => (
          <li key={s.name} data-state={s.state} aria-current={s.state === 'current' ? 'step' : undefined} aria-label={`${s.name}${WORD[s.state]}`}>
            <span className={styles.node} aria-hidden="true">{s.state === 'done' ? '✓' : s.state === 'current' ? <Spin /> : i + 1}</span>
            <span className={styles.stepName}>{s.name}</span>
          </li>
        ))}
      </ol>
      <p className={styles.stripLine} role="status" aria-label="Now">{strip.line}</p>
      <div className={styles.bar} data-open={strip.pct === null || undefined} role="progressbar" aria-label="Progress" aria-valuemin={0} aria-valuemax={100} aria-valuenow={strip.pct ?? undefined}>
        <i ref={(el) => el?.style.setProperty('--pct', `${strip.pct ?? 0}%`)} />
      </div>
      {run.pending.error && <InlineError title="The assistant could not answer" error={run.pending.error} />}
    </section>
  );
}
