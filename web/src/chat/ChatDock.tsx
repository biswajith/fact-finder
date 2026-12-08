import { useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react';
import { CHAT_WIDTH_DEFAULT, CHAT_WIDTH_MAX, CHAT_WIDTH_MIN, clampChatWidth, readChatWidth, saveChatWidth } from '../lib/chatWidth';
import styles from './Chat.module.css';
import { ChatPanel } from './ChatPanel';

/** The chat docked at the right edge, its width dragged at its left edge (or with the arrow keys) between 340 and 960 px, with room kept for the page.
 *  It holds the chat of `bid`, or the panel given as `children` (the Bids page's chat). */
export function ChatDock(props: { bid: string; onClose: () => void; children?: undefined } | { children: ReactNode; bid?: undefined; onClose?: undefined }) {
  const [width, setWidthState] = useState(() => clampChatWidth(readChatWidth(), window.innerWidth));
  const [dragging, setDragging] = useState(false);
  const dock = useRef<HTMLDivElement>(null);
  // The width is a number the user drags, so it cannot be a class; it is handed to the stylesheet as one variable.
  useLayoutEffect(() => { dock.current?.style.setProperty('--chat-w', `${width}px`); }, [width]);
  const setWidth = (w: number) => { const next = clampChatWidth(w, window.innerWidth); setWidthState(next); saveChatWidth(next); };
  useEffect(() => {
    const on = () => setWidthState((w) => clampChatWidth(w, window.innerWidth));
    window.addEventListener('resize', on);
    return () => window.removeEventListener('resize', on);
  }, []);
  const down = (e: PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const right = e.currentTarget.parentElement?.getBoundingClientRect().right ?? window.innerWidth;
    setDragging(true);
    const move = (ev: globalThis.PointerEvent) => setWidth(right - ev.clientX);
    const up = () => { setDragging(false); window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up); };
    window.addEventListener('pointermove', move);
    window.addEventListener('pointerup', up);
  };
  const key = (e: KeyboardEvent<HTMLDivElement>) => {
    const step = e.shiftKey ? 80 : 24;
    const next = ({ ArrowLeft: width + step, ArrowRight: width - step, Home: CHAT_WIDTH_MAX, End: CHAT_WIDTH_MIN } as Record<string, number>)[e.key];
    if (next === undefined) return;
    e.preventDefault();
    setWidth(next);
  };
  return (
    <div className={styles.dock} ref={dock}>
      <div className={`${styles.resizer} ${dragging ? styles.dragging : ''}`} role="separator" aria-orientation="vertical" aria-label="Width of the chat"
        aria-valuemin={CHAT_WIDTH_MIN} aria-valuemax={CHAT_WIDTH_MAX} aria-valuenow={width} tabIndex={0}
        title="Drag to resize. Double-click to reset." onPointerDown={down} onKeyDown={key} onDoubleClick={() => setWidth(CHAT_WIDTH_DEFAULT)} />
      {props.bid !== undefined ? <ChatPanel bid={props.bid} onClose={props.onClose} /> : props.children}
    </div>
  );
}
