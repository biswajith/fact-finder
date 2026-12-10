// The Overview's cards as one column of folding sections, in the order the bid's two-column layout reads. The first card starts open;
// any number can be open at once. A card the address points at (`?card=<id>`, as the chat or "show again" leaves it) opens and is
// scrolled to. Which are open is kept for the page visit only.
import { ActionButton } from '@adobe/react-spectrum';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router';
import type { Card, OverviewArrangement } from '../api/types';
import { isLocked } from '../lib/arrangementView';
import type { LiveRuns } from '../lib/cardsView';
import { readingOrder, type Layout } from '../lib/overviewLayout';
import page from '../ui/Page.module.css';
import { CardView } from './CardView';
import styles from './OverviewPage.module.css';

/** The cards the assistant added or picked, by the arrangement's reasons. */
export const byAssistantIn = (arrangement: OverviewArrangement | undefined, id: string): boolean =>
  arrangement?.planned === true && arrangement.why.some((x) => x.key === id && (x.kind === 'added' || x.kind === 'library'));

/** The cards the page draws, top to bottom: the layout's reading order, the ones the bid has. */
export const shownKeys = (layout: Layout, cards: Card[]): string[] => readingOrder(layout).filter((k) => cards.some((c) => c.id === k));

/** Which cards are open: until the reader opens or closes one, the first only; then what they chose. A card the address names opens. */
function useOpen(keys: string[]) {
  const [chosen, setChosen] = useState<Set<string> | null>(null);
  const [params] = useSearchParams();
  const focus = params.get('card') ?? '';
  const open = chosen ?? new Set(keys.slice(0, 1));
  const inList = keys.includes(focus);
  useEffect(() => {
    if (!inList) return;
    setChosen((x) => new Set(x ?? [keys[0]]).add(focus));
    // eslint-disable-next-line react-hooks/exhaustive-deps -- only when the address names a card, not each time the list changes
  }, [focus, inList]);
  useEffect(() => {
    if (inList) document.getElementById(`card-${focus}`)?.scrollIntoView?.({ block: 'start' });
  }, [focus, inList, open.has(focus)]); // eslint-disable-line react-hooks/exhaustive-deps -- once the card has opened
  const toggle = (k: string) => setChosen(() => { const n = new Set(open); if (n.has(k)) n.delete(k); else n.add(k); return n; });
  const allOpen = keys.length > 0 && keys.every((k) => open.has(k));
  return { open, toggle, allOpen, flash: inList ? focus : '', setAll: (on: boolean) => setChosen(on ? new Set(keys) : new Set()) };
}

/** After a card moves, it is scrolled into view where it now is (open or closed as it was). */
function useScrollMoved(keys: string[]) {
  const [moved, setMoved] = useState('');
  const order = keys.join('\n');
  useEffect(() => {
    if (!moved) return;
    document.getElementById(`card-${moved}`)?.scrollIntoView?.({ block: 'nearest' });
    setMoved('');
  }, [moved, order]);
  return setMoved;
}

interface Props {
  bid: string; layout: Layout; cards: Card[]; live: LiveRuns; arrangement: OverviewArrangement | undefined; noKey: boolean;
  onHide: (key: string) => void; onEdit: (card: Card) => void; onAsk: (card: Card) => void; onMove: (key: string, dir: 'up' | 'down') => void;
}

export function CardStack({ bid, layout, cards, live, arrangement, noKey, onHide, onEdit, onAsk, onMove }: Props) {
  const keys = shownKeys(layout, cards);
  const { open, toggle, allOpen, flash, setAll } = useOpen(keys);
  const scrollTo = useScrollMoved(keys);
  if (keys.length === 0) return <p className={page.empty}>Every card is hidden. Bring one back with Customize.</p>;
  return (
    <div className={styles.stack}>
      <div className={styles.stackHead}>
        <span>{keys.length} {keys.length === 1 ? 'card' : 'cards'}</span>
        <ActionButton isQuiet onPress={() => setAll(!allOpen)}>{allOpen ? 'Collapse all' : 'Expand all'}</ActionButton>
      </div>
      {keys.map((key, i) => {
        const c = cards.find((x) => x.id === key);
        if (!c) return null;
        return <CardView key={key} bid={bid} card={c} live={live[key]} open={open.has(key)} onToggle={() => toggle(key)} noKey={noKey}
          onHide={() => onHide(key)} onEdit={() => onEdit(c)} onAsk={() => onAsk(c)} flash={flash === key}
          onMove={(dir) => { scrollTo(key); onMove(key, dir); }} first={i === 0} last={i === keys.length - 1} byAssistant={byAssistantIn(arrangement, key)} locked={isLocked(arrangement, key)} />;
      })}
    </div>
  );
}
