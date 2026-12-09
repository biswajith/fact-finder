// The parts of the outline as tiles while it is made: how full each is, what it is doing, and how many sub-sections its plan has.
import type { LivePart, PartState } from '../lib/outlineLive';
import { cleanTitle } from '../lib/outlinePageView';
import { tilesOf, type Tile } from '../lib/outlineRun';
import { subsWord } from '../lib/outlineSubs';
import { Spin } from './Beats';
import { useO } from './ctx';
import page from './outline.module.css';
import styles from './runview.module.css';

const PHASE: Record<PartState, string> = { waiting: 'waiting', placing: 'placing items', writing: 'writing the plan', ready: 'ready' };

function PartTile({ part, tile, no }: { part: LivePart; tile: Tile; no: number | undefined }) {
  const { goPlace } = useO();
  const title = cleanTitle(part.title);
  const items = `${tile.items} ${tile.items === 1 ? 'item' : 'items'}`;
  const subs = tile.subs > 0 ? subsWord(tile.subs) : '';
  return (
    <li className={styles.tileLi}>
      <button type="button" className={styles.tile} data-state={tile.state} data-dim={tile.dim || undefined} aria-label={`${no ? `Part ${no}: ` : ''}${title}, ${PHASE[tile.state]}, ${items}${subs ? `, ${subs}` : ''}`} onClick={() => goPlace(part.key)}>
        <span className={styles.tileTop}>
          <span className={styles.tileNo}>{no ?? '+'}</span>
          <span className={styles.tileState} aria-hidden="true">{tile.state === 'writing' ? <Spin /> : tile.state === 'ready' ? '✓' : ''}</span>
        </span>
        <span className={`${styles.tileTitle} ${page.clamp}`}>{title}</span>
        <span className={styles.tileBar} aria-hidden="true"><i ref={(el) => el?.style.setProperty('--pct', `${tile.pct}%`)} /></span>
        <span className={styles.tileCount}>{items}</span>
        {subs && <span className={styles.tileCount}>{subs}</span>}
      </button>
    </li>
  );
}

/** One tile per part, in order; a click opens the part. */
export function PartsGrid({ parts, touched }: { parts: LivePart[]; touched: Set<string> | null }) {
  const { numbers } = useO();
  if (parts.length === 0) return <p className={page.muted}>The parts show here once I find them.</p>;
  const tiles = tilesOf(parts, touched);
  return (
    <ul className={styles.grid} aria-label="Parts">
      {parts.map((p, i) => <PartTile key={p.key} part={p} tile={tiles[i]} no={numbers[p.key]} />)}
    </ul>
  );
}
