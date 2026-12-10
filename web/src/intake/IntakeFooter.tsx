import { Button } from '@adobe/react-spectrum';
import { blockerOf, canGoNext, leftOutNote, nextLabel, previousStep } from '../lib/intakeView';
import styles from './IntakePage.module.css';
import type { IntakeFlow } from './useIntakeFlow';

/** Back and Next, and the reason Next is not open yet. */
export function IntakeFooter({ flow }: { flow: IntakeFlow }) {
  const { w, input } = flow;
  return (
    <div className={styles.footer}>
      <div className={styles.footerIn}>
        {w.step !== 'details' && <Button variant="secondary" style="outline" onPress={() => flow.go(previousStep(input.bid, w.step))}>Back</Button>}
        <div className={styles.grow} />
        <span className={styles.note} role="status" aria-label="Next step">{blockerOf(input) || leftOutNote(input)}</span>
        <Button variant="accent" isDisabled={!canGoNext(input) || flow.form.saving} onPress={flow.next}>{nextLabel(input.bid, w.step)}</Button>
      </div>
    </div>
  );
}
