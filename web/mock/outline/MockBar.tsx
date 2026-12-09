import { useState } from 'react';
import { useO } from './ctx';
import type { Speed, useReplay } from './useReplay';
import s from './outline.module.css';

const SPEEDS: { v: Speed; label: string }[] = [{ v: 1, label: '1×' }, { v: 3, label: '3×' }, { v: 'instant', label: 'Instant' }];

/** MOCK ONLY: the controls of the drafting replay. Nothing like it exists in the real app. */
export function MockBar({ rp }: { rp: ReturnType<typeof useReplay> }) {
  const [open, setOpen] = useState(true);
  const { replay, live, visual, setVisual } = useO();
  return (
    <div className={s.mockBar} role="group" aria-label="Mock controls">
      <button type="button" className={s.mockHead} aria-expanded={open} onClick={() => setOpen(!open)}>Mock {open ? '▾' : '▸'}</button>
      {open && (
        <div className={s.mockBody}>
          <button type="button" className={s.opt} onClick={replay.start}>Replay drafting</button>
          <div className={s.mockRow} role="group" aria-label="Speed">
            {SPEEDS.map((x) => <button key={x.label} type="button" className={s.fchip} aria-pressed={rp.speed === x.v} onClick={() => rp.setSpeed(x.v)}>{x.label}</button>)}
          </div>
          <div className={s.mockRow} role="group" aria-label="Progress">
            <span>Progress:</span>
            <button type="button" className={s.fchip} aria-pressed={visual} onClick={() => setVisual(true)}>Visual</button>
            <button type="button" className={s.fchip} aria-pressed={!visual} onClick={() => setVisual(false)}>Today</button>
          </div>
          <div className={s.mockRow}>
            <button type="button" className={s.fchip} aria-pressed={rp.paused} disabled={!rp.playing} onClick={() => rp.pause(!rp.paused)}>{rp.paused ? 'Resume' : 'Pause'}</button>
            <button type="button" className={s.fchip} disabled={live.status === 'empty' && !rp.playing} onClick={rp.clear}>Show empty state</button>
          </div>
        </div>
      )}
    </div>
  );
}
