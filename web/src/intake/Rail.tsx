import type { StepInfo, StepKey } from '../lib/intakeView';
import styles from './Rail.module.css';

const mark = (st: StepInfo, i: number): string => {
  if (st.state === 'done' || (st.key === 'run' && st.sub === 'Finished')) return '✓';
  return st.state === 'skipped' ? '–' : String(i + 1);
};

/** The five steps of the intake, each with a line saying where it stands. */
export function Rail({ steps, onGo }: { steps: StepInfo[]; onGo: (step: StepKey) => void }) {
  return (
    <nav className={styles.rail} aria-label="Intake steps">
      {steps.map((st, i) => (
        <button
          key={st.key}
          type="button"
          className={`${styles.step} ${styles[st.state]}`}
          aria-current={st.state === 'current' ? 'step' : undefined}
          aria-disabled={!st.enabled}
          aria-label={`Step ${i + 1}, ${st.title}: ${st.sub}`}
          onClick={() => st.enabled && onGo(st.key)}
        >
          <span className={styles.dot} aria-hidden>{mark(st, i)}</span>
          <span>
            <div className={styles.title}>{st.title}</div>
            <div className={styles.sub}>{st.sub}</div>
          </span>
        </button>
      ))}
    </nav>
  );
}
