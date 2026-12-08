// The small pieces the live drafting is told with: a spinner, a finding's beat as a chip, and a line of words whose part titles open the part.
import { BEAT_NAME, type Stage } from '../lib/outlineBuild';
import { withPartLinks } from '../lib/outlineLive';
import { cleanTitle } from '../lib/outlinePageView';
import { useO } from './ctx';
import styles from './drafting.module.css';

export const Spin = () => <i className={styles.spin} aria-hidden="true" />;

/** A beat's name as a chip: what stage the fix is in; a spinner while it is still going on. */
export function BeatChip({ stage, live }: { stage: Stage; live?: boolean }) {
  return <span className={styles.chip} data-stage={stage}>{live && <Spin />}{BEAT_NAME[stage]}</span>;
}

/** Words with each part's title in them as a link that opens the part. */
export function Say({ text }: { text: string }) {
  const { o, go } = useO();
  return (
    <>
      {withPartLinks(text, o.parts.map((p) => ({ key: p.key, title: p.title }))).map((piece, i) => (
        typeof piece === 'string'
          ? <span key={i}>{piece}</span>
          : <button key={i} type="button" className={styles.textLink} aria-label={`Open ${cleanTitle(piece.title)}`} onClick={() => go({ t: 'part', key: piece.key })}>{piece.title}</button>
      ))}
    </>
  );
}
