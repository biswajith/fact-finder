import { ActionButton, Item, Picker } from '@adobe/react-spectrum';
import type { MatrixPlace, MatrixView } from '../api/types';
import { STATUS_LABEL, needsConfirm, placeLabel } from '../lib/matrixView';
import { Chip, type Tone } from '../ui/Chip';
import styles from './MatrixPage.module.css';

const TONE: Record<string, Tone> = { confirmed: 'ok', cited: 'info', suggested: 'warn' };

/** Where something is answered: its places, how sure we are, and the unit that says so. */
export function PlaceChips({ view, place }: { view: MatrixView; place: MatrixPlace }) {
  if (!place.targets.length) return <Chip tone="bad">No place yet</Chip>;
  const why = place.cite ? `Says so: ${place.cite}` : place.why || undefined;
  return (
    <span className={styles.chips}>
      {place.targets.map((t) => <span key={t} className={styles.place}>{placeLabel(view, t)}</span>)}
      {place.status && <Chip tone={TONE[place.status] ?? 'neutral'} title={why}>{STATUS_LABEL[place.status] ?? place.status}</Chip>}
    </span>
  );
}

/** Confirm the place as it is, or move it to one other place. */
export function PlaceControls({ view, place, label, onPlace }: {
  view: MatrixView; place: MatrixPlace; label: string; onPlace: (targets: string[]) => void;
}) {
  return (
    <span className={styles.controls}>
      {needsConfirm(place) && <ActionButton isQuiet onPress={() => onPlace(place.targets)}>Confirm</ActionButton>}
      <Picker aria-label={`Move ${label}`} placeholder="Move to…" isQuiet width="size-2000" selectedKey={null}
        onSelectionChange={(k) => k !== null && onPlace([String(k)])}>
        {Object.entries(view.places).map(([key, text]) => <Item key={key}>{text}</Item>)}
      </Picker>
    </span>
  );
}
