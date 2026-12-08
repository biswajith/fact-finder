import { useCallback, useEffect, useReducer } from 'react';
import { IDLE, apply, fullScript, partialStart, type LiveState, type Timed } from './replay';

/** MOCK ONLY. Plays a script of build events at a speed the mock bar sets. The reducer is pure, so React StrictMode can run it twice. */
export type Speed = 1 | 3 | 'instant';
interface Run { live: LiveState; script: Timed[]; cursor: number; vt: number; speed: Speed; paused: boolean }
type Act =
  | { t: 'start' } | { t: 'partial'; keys: string[] } | { t: 'clear' } | { t: 'tick'; dt: number }
  | { t: 'speed'; speed: Speed } | { t: 'pause'; on: boolean } | { t: 'dismiss' };

const INIT: Run = { live: IDLE, script: [], cursor: 0, vt: 0, speed: 1, paused: false };
const FACTOR = (s: Speed) => (s === 'instant' ? 1e7 : s);

function reduce(r: Run, a: Act): Run {
  switch (a.t) {
    case 'start': return { ...r, live: { ...IDLE, status: 'empty' }, script: fullScript(), cursor: 0, vt: 0, paused: false };
    case 'partial': { const p = partialStart(a.keys); return { ...r, live: p.live, script: p.script, cursor: 0, vt: 0, paused: false }; }
    case 'clear': return { ...r, live: { ...IDLE, status: 'empty' }, script: [], cursor: 0, vt: 0 };
    case 'speed': return { ...r, speed: a.speed };
    case 'pause': return { ...r, paused: a.on };
    case 'dismiss': return { ...r, live: { ...r.live, dismissed: true } };
    case 'tick': {
      if (r.paused || r.cursor >= r.script.length) return r;
      const vt = r.vt + a.dt * FACTOR(r.speed);
      let { live, cursor } = r;
      while (cursor < r.script.length && r.script[cursor].at <= vt) { live = apply(live, r.script[cursor].ev); cursor++; }
      return { ...r, live, cursor, vt };
    }
  }
}

export function useReplay() {
  const [r, dispatch] = useReducer(reduce, INIT);
  const playing = r.cursor < r.script.length && !r.paused;
  useEffect(() => {
    if (!playing) return;
    const id = window.setInterval(() => dispatch({ t: 'tick', dt: 50 }), 50);
    return () => window.clearInterval(id);
  }, [playing]);
  return {
    live: r.live, speed: r.speed, paused: r.paused, playing: r.cursor < r.script.length,
    start: useCallback(() => dispatch({ t: 'start' }), []),
    partial: useCallback((keys: string[]) => dispatch({ t: 'partial', keys }), []),
    clear: useCallback(() => dispatch({ t: 'clear' }), []),
    setSpeed: useCallback((speed: Speed) => dispatch({ t: 'speed', speed }), []),
    pause: useCallback((on: boolean) => dispatch({ t: 'pause', on }), []),
    dismiss: useCallback(() => dispatch({ t: 'dismiss' }), []),
  };
}
