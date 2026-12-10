import type { ChatTiming, TurnTiming } from '../api/types';
import { barLabel, barPieces, biggestFirst, dollars, mostWords, parallelWords, percent, secondsWords, stageColour, worthKnowing } from '../lib/devView';
import styles from './TimingViews.module.css';

const Swatch = ({ colour }: { colour: string }) => <svg className={styles.swatch} viewBox="0 0 10 10" aria-hidden><rect width={10} height={10} rx={2} fill={colour} /></svg>;

/** One turn's time as a stacked bar of its stages, a sentence on the biggest, and a legend with every stage's seconds. */
export function StageBar({ timing }: { timing: TurnTiming }) {
  const pieces = barPieces(timing.groups);
  if (pieces.length === 0) return null;
  const shown = pieces.filter((p) => !p.tiny);
  const whole = shown.reduce((t, p) => t + p.width, 0);
  const bar = shown.map((p, i) => ({ ...p, x: (100 * shown.slice(0, i).reduce((t, q) => t + q.width, 0)) / whole, width: (100 * p.width) / whole }));
  return (
    <div className={styles.turn}>
      <svg className={styles.bar} viewBox="0 0 100 10" preserveAspectRatio="none" role="img" aria-label={barLabel(pieces)}>
        {bar.map((p) => <rect key={p.group} x={p.x} width={p.width} height={10} fill={p.colour} />)}
      </svg>
      <p className={styles.most}>{mostWords(timing.groups, timing.first_words_at)}</p>
      <ul className={styles.legend} aria-label="Seconds by stage">
        {pieces.map((p) => (
          <li key={p.group}><Swatch colour={p.colour} />{p.label} {secondsWords(p.seconds)}</li>
        ))}
      </ul>
      {parallelWords(timing.groups) && <p className={styles.most}>{parallelWords(timing.groups)}</p>}
    </div>
  );
}

/** "Where the chat spends its time": the stages that took time, biggest first and highlighted, then the counts worth knowing. */
export function TimingTable({ timing, scope }: { timing: ChatTiming; scope: string }) {
  const rows = biggestFirst(timing.groups);
  const notes = worthKnowing(timing);
  return (
    <section className={styles.table} aria-label={`Where the chat spends its time, ${scope}`}>
      <h3 className={styles.title}>Where the chat spends its time</h3>
      {rows.length === 0 ? <p className={styles.none}>No time was logged.</p> : (
        <table>
          <thead>
            <tr><th scope="col">Stage</th><th scope="col">What it is</th><th scope="col" className={styles.num}>Times</th><th scope="col" className={styles.num}>Seconds</th>
              <th scope="col" className={styles.num}>Share</th><th scope="col" className={styles.num}>Dollars</th></tr>
          </thead>
          <tbody>
            {rows.map((g, i) => (
              <tr key={g.group} className={i === 0 && !g.parallel ? styles.biggest : ''} aria-current={i === 0 && !g.parallel ? 'true' : undefined}>
                <th scope="row"><Swatch colour={stageColour(g.group)} />{g.label}</th>
                <td>{g.about}</td>
                <td className={styles.num}>{g.calls || '-'}</td>
                <td className={styles.num}>{secondsWords(g.seconds)}{g.parallel ? ' (added up)' : ''}</td>
                <td className={styles.num}>{percent(g.share)}</td>
                <td className={styles.num}>{g.usd ? dollars(g.usd) : '-'}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {notes.length > 0 && (
        <div className={styles.worth}>
          <b>Worth knowing</b>
          <ul>{notes.map((n) => <li key={n}>{n}</li>)}</ul>
        </div>
      )}
    </section>
  );
}
