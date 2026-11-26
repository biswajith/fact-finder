import { ProgressCircle } from '@adobe/react-spectrum';
import type { Lines } from '../api/types';
import { InlineError } from '../ui/InlineError';
import styles from './SpeakersStep.module.css';

const tone = (i: number | undefined): string => (i === undefined ? styles.spNone : styles[`sp${i % 8}`]);

/** The lines of a call, each with the colour of who speaks it. */
export function Transcript({ lines, colours, hover, loading, error }: {
  lines: Lines['lines']; colours: Map<string, number>; hover: string | null; loading: boolean; error: unknown;
}) {
  return (
    <div>
      <div className={styles.head}><strong>Transcript</strong></div>
      {error ? <InlineError title="The transcript could not be loaded" error={error} /> : null}
      {loading && <ProgressCircle isIndeterminate aria-label="Loading the transcript" />}
      <div className={styles.transcript} role="list" aria-label="Transcript lines">
        {lines.map((l) => (
          <div role="listitem" key={l.id} className={`${styles.line} ${tone(colours.get(l.speaker))} ${l.speaker ? '' : styles.none} ${hover && hover === l.speaker ? styles.hi : ''}`}>
            <span className={styles.stripe} />
            <div>
              {l.speaker && <div className={styles.who}>{l.speaker}</div>}
              <div>{l.text}</div>
              {!l.speaker && <div className={styles.small}>No one speaks this line</div>}
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
