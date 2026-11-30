import { ActionGroup, Badge, Item, Picker } from '@adobe/react-spectrum';
import MagicWand from '@spectrum-icons/workflow/MagicWand';
import type { Speaker } from '../api/types';
import { SIDE_LABEL, suggestionOf } from '../lib/speakersView';
import styles from './SpeakersStep.module.css';

interface Props {
  speakers: Speaker[];
  team: Set<string>;
  counts: Map<string, number>;
  onHover: (name: string | null) => void;
  onSide: (id: string, side: string, actsFor?: string) => void;
}

function Why({ p }: { p: Speaker }) {
  const suggested = suggestionOf(p);
  return (
    <div className={styles.why}>
      <MagicWand size="XS" />
      {suggested ? <span>Suggested {SIDE_LABEL[suggested]}: {p.why}</span> : <span>No suggestion{p.why && p.why !== 'none' ? `. ${p.why}` : ''}</span>}
    </div>
  );
}

function Details({ p, lines }: { p: Speaker; lines: number }) {
  return <div className={styles.small}>{[p.organisation, p.title, `${lines} ${lines === 1 ? 'line' : 'lines'}`].filter(Boolean).join(' · ')}</div>;
}

/** The people of a call, each with the model's suggestion and the side buttons. */
export function PeopleList({ speakers, team, counts, onHover, onSide }: Props) {
  return (
    <div className={styles.people}>
      {speakers.map((p, i) => (
        <div className={`${styles.person} ${styles[`sp${i % 8}`]}`} key={p.id} onMouseEnter={() => onHover(p.name)} onMouseLeave={() => onHover(null)}>
          <span className={styles.swatch} />
          <div className={styles.min0}>
            <div className={styles.name}>{p.name}{team.has(p.name) && <Badge variant="info" UNSAFE_className={styles.team}>Team</Badge>}</div>
            <Details p={p} lines={counts.get(p.name) ?? 0} />
            <Why p={p} />
            {p.side === 'other' && (
              <Picker label="Acts for" labelPosition="side" isQuiet selectedKey={p.acts_for || 'none'} width="size-3400" marginTop="size-50"
                onSelectionChange={(k) => onSide(p.id, 'other', k === 'none' ? '' : String(k))}>
                <Item key="none">Neither side</Item>
                <Item key="buyer">The buyer</Item>
                <Item key="ours">Our team</Item>
              </Picker>
            )}
          </div>
          <ActionGroup aria-label={`Side of ${p.name}`} selectionMode="single" selectedKeys={p.side && p.side !== 'unknown' ? [p.side] : []} density="compact" isEmphasized
            onSelectionChange={(k) => { const v = [...k][0]; if (v) onSide(p.id, String(v)); }}>
            <Item key="buyer">Buyer</Item>
            <Item key="ours">Our team</Item>
            <Item key="other">Other</Item>
          </ActionGroup>
        </div>
      ))}
    </div>
  );
}
