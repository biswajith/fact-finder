import { ActionButton, Button, Item, Menu, MenuTrigger, Text, TooltipTrigger, Tooltip } from '@adobe/react-spectrum';
import Add from '@spectrum-icons/workflow/Add';
import ArrowDown from '@spectrum-icons/workflow/ArrowDown';
import ArrowUp from '@spectrum-icons/workflow/ArrowUp';
import DragHandle from '@spectrum-icons/workflow/DragHandle';
import Maximize from '@spectrum-icons/workflow/Maximize';
import Minimize from '@spectrum-icons/workflow/Minimize';
import VisibilityOff from '@spectrum-icons/workflow/VisibilityOff';
import { useState, type DragEvent, type ReactNode } from 'react';
import { canMove, cardTitle, hide, moveBefore, moveBy, setWidth, show, type Layout, type LayoutCard } from '../lib/overviewLayout';
import styles from './LayoutEditor.module.css';

interface BarProps { layout: Layout; titles: Map<string, string>; saved: boolean; onChange: (l: Layout) => void; onReset: () => void; onDone: () => void }

/** The header's buttons while the layout is being edited: bring a hidden card back, go back to the default, finish. */
export function EditBar({ layout, titles, saved, onChange, onReset, onDone }: BarProps) {
  return (
    <>
      <MenuTrigger>
        <ActionButton isDisabled={layout.hidden.length === 0} aria-label="Add a hidden card back"><Add /><Text>Add card</Text></ActionButton>
        <Menu onAction={(k) => onChange(show(layout, String(k)))}>
          {layout.hidden.map((k) => <Item key={k}>{cardTitle(k, titles)}</Item>)}
        </Menu>
      </MenuTrigger>
      <Button variant="secondary" isDisabled={!saved} onPress={onReset}>Reset to default</Button>
      <Button variant="accent" onPress={onDone}>Done</Button>
    </>
  );
}

/** Which card is being dragged, and which one it would land before. One per page. */
export function useDrag(layout: Layout, onChange: (l: Layout) => void) {
  const [dragging, setDragging] = useState<string | null>(null);
  const [over, setOver] = useState<string | null>(null);
  const end = () => { setDragging(null); setOver(null); };
  return {
    dragging, over,
    start: (key: string) => (e: DragEvent) => { e.dataTransfer.effectAllowed = 'move'; e.dataTransfer.setData('text/plain', key); setDragging(key); },
    enter: (key: string) => (e: DragEvent) => { if (dragging) { e.preventDefault(); setOver(key); } },
    drop: (key: string) => (e: DragEvent) => { e.preventDefault(); if (dragging) onChange(moveBefore(layout, dragging, key)); end(); },
    end,
  };
}

type Drag = ReturnType<typeof useDrag>;

function Tool({ label, onPress, isDisabled, children }: { label: string; onPress: () => void; isDisabled?: boolean; children: ReactNode }) {
  return (
    <TooltipTrigger delay={400}>
      <ActionButton isQuiet aria-label={label} isDisabled={isDisabled} onPress={onPress}>{children}</ActionButton>
      <Tooltip>{label}</Tooltip>
    </TooltipTrigger>
  );
}

interface FrameProps { card: LayoutCard; layout: Layout; title: string; drag: Drag; onChange: (l: Layout) => void; children: ReactNode }

/** A card while the layout is edited: a bar to drag it by, move it, make it half or full width, or hide it; under it, a short preview. */
export function EditFrame({ card, layout, title, drag, onChange, children }: FrameProps) {
  const { key, width } = card;
  const cls = [styles.frame, drag.dragging === key && styles.lifted, drag.over === key && drag.dragging !== key && styles.target].filter(Boolean).join(' ');
  return (
    <section className={cls} aria-label={title} draggable onDragStart={drag.start(key)} onDragEnd={drag.end}
      onDragOver={drag.enter(key)} onDrop={drag.drop(key)}>
      <div className={styles.bar}>
        <span className={styles.grip} aria-hidden><DragHandle size="S" /></span>
        <span className={styles.title}>{title}</span>
        <Tool label="Move earlier" isDisabled={!canMove(layout, key, -1)} onPress={() => onChange(moveBy(layout, key, -1))}><ArrowUp /></Tool>
        <Tool label="Move later" isDisabled={!canMove(layout, key, 1)} onPress={() => onChange(moveBy(layout, key, 1))}><ArrowDown /></Tool>
        {width === 'half'
          ? <Tool label="Full width" onPress={() => onChange(setWidth(layout, key, 'full'))}><Maximize /></Tool>
          : <Tool label="Half width" onPress={() => onChange(setWidth(layout, key, 'half'))}><Minimize /></Tool>}
        <Tool label="Hide this card" onPress={() => onChange(hide(layout, key))}><VisibilityOff /></Tool>
      </div>
      <div className={styles.preview}>{children}</div>
    </section>
  );
}
