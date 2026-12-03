/** The widgets of the Durham bid and the library every bid shares, kept in the browser so the mock remembers them. */
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { sections } from '../durham';
import { BUILTINS, PROFILES, SEED_LIBRARY, builtinWritten, write, type Layout, type WidgetDef, type Width, type Written } from './model';

export interface Inst { status: 'writing' | 'done'; written?: Written; at: number; version: number }

interface State {
  library: WidgetDef[];
  bidDefs: WidgetDef[];
  insts: Record<string, Inst>;
  layout: Layout;
  profile: string;
  customized: boolean;
  dismissed: string[];
}

const KEY = 'widgets-mock-v1';
const WRITE_MS = 1600;
/** Tables, charts and timelines need the room: they start full width. */
const wide = (d: Pick<WidgetDef, 'shape'>): Width => (['table', 'chart', 'dates', 'tiles'].includes(d.shape) ? 'full' : 'half');

function fresh(): State {
  const insts: Record<string, Inst> = {};
  for (const d of BUILTINS) {
    const stale = sections.find((s) => s.key === d.id)?.stale;
    insts[d.id] = { status: 'done', written: builtinWritten(d.id), at: Date.now() - 3 * 3600_000, version: stale ? 0 : 1 };
  }
  const p = PROFILES[0];
  return { library: SEED_LIBRARY, bidDefs: [], insts, layout: structuredClone(p.layout), profile: p.key, customized: false, dismissed: [] };
}

function load(): State {
  try {
    const raw = localStorage.getItem(KEY);
    if (raw) {
      const s = JSON.parse(raw) as State;
      for (const i of Object.values(s.insts)) if (i.status === 'writing') i.status = 'done';
      return s;
    }
  } catch { /* a broken save starts over */ }
  return fresh();
}

export interface Widgets {
  s: State;
  def: (id: string) => WidgetDef | undefined;
  allDefs: WidgetDef[];
  isStale: (id: string) => boolean;
  shown: (id: string) => boolean;
  ensure: (id: string) => void;
  rewrite: (id: string) => void;
  add: (id: string, width?: Width) => void;
  create: (d: Omit<WidgetDef, 'id' | 'origin' | 'version'>, o: { library: boolean; show: boolean; id?: string; written?: Written }) => string;
  update: (id: string, patch: Partial<WidgetDef>) => void;
  copy: (id: string) => string;
  toLibrary: (id: string) => void;
  deleteDef: (id: string) => void;
  hide: (id: string) => void;
  remove: (id: string) => void;
  move: (id: string, step: -1 | 1) => void;
  setWidth: (id: string, w: Width) => void;
  setProfile: (key: string) => void;
  dismiss: (id: string) => void;
  reset: () => void;
}

const Ctx = createContext<Widgets | null>(null);

export function WidgetsProvider({ children }: { children: ReactNode }) {
  const [s, setS] = useState<State>(load);
  const timers = useRef(new Map<string, number>());
  useEffect(() => { localStorage.setItem(KEY, JSON.stringify(s)); }, [s]);

  const allDefs = useMemo(() => [...BUILTINS, ...s.library, ...s.bidDefs], [s.library, s.bidDefs]);
  const def = useCallback((id: string) => allDefs.find((d) => d.id === id), [allDefs]);

  const startWriting = useCallback((id: string, d: WidgetDef) => {
    if (timers.current.has(id)) return;
    setS((p) => ({ ...p, insts: { ...p.insts, [id]: { ...(p.insts[id] ?? { at: 0, version: 0 }), status: 'writing' } } }));
    const t = window.setTimeout(() => {
      timers.current.delete(id);
      setS((p) => ({ ...p, insts: { ...p.insts, [id]: { status: 'done', written: write(d), at: Date.now(), version: d.version } } }));
    }, WRITE_MS);
    timers.current.set(id, t);
  }, []);

  const isStale = useCallback((id: string) => {
    const d = def(id); const i = s.insts[id];
    return !!d && !!i && i.status === 'done' && i.version !== d.version;
  }, [def, s.insts]);

  const ensure = useCallback((id: string) => {
    const d = def(id); const i = s.insts[id];
    if (!d || (i && i.status === 'writing')) return;
    if (!i || !i.written || (i.version !== d.version && d.refresh !== 'by_hand' && d.origin !== 'builtin')) startWriting(id, d);
  }, [def, s.insts, startWriting]);

  const rewrite = useCallback((id: string) => { const d = def(id); if (d) startWriting(id, d); }, [def, startWriting]);

  const shown = useCallback((id: string) => s.layout.cards.some((c) => c.id === id), [s.layout]);

  const edit = (f: (l: Layout) => Layout) => setS((p) => ({ ...p, layout: f(p.layout), customized: true }));

  const add = useCallback((id: string, width?: Width) => {
    const d = allDefs.find((x) => x.id === id);
    edit((l) => (l.cards.some((c) => c.id === id) ? l : { cards: [...l.cards, { id, width: width ?? (d ? wide(d) : 'half') }], hidden: l.hidden.filter((h) => h !== id) }));
  }, [allDefs]);

  const create: Widgets['create'] = useCallback((d, o) => {
    const id = o.id ?? `${o.library ? 'lib' : 'bid'}_${Math.random().toString(36).slice(2, 8)}`;
    const full: WidgetDef = { ...d, id, origin: o.library ? 'library' : 'bid', version: 1 };
    setS((p) => {
      const insts = o.written ? { ...p.insts, [id]: { status: 'done' as const, written: o.written, at: Date.now(), version: 1 } } : p.insts;
      const lists = o.library ? { library: [...p.library.filter((x) => x.id !== id), full] } : { bidDefs: [...p.bidDefs.filter((x) => x.id !== id), full] };
      const layout = o.show && !p.layout.cards.some((c) => c.id === id) ? { ...p.layout, cards: [...p.layout.cards, { id, width: wide(full) }] } : p.layout;
      return { ...p, ...lists, insts, layout, customized: p.customized || o.show };
    });
    return id;
  }, []);

  const update = useCallback((id: string, patch: Partial<WidgetDef>) => setS((p) => {
    const bump = (d: WidgetDef) => (d.id === id ? { ...d, ...patch, version: d.version + 1 } : d);
    return { ...p, library: p.library.map(bump), bidDefs: p.bidDefs.map(bump) };
  }), []);

  const copy = useCallback((id: string) => {
    const d = def(id)!;
    return create({ title: `${d.title} (my copy)`, about: d.about, scope: structuredClone(d.scope), shape: d.shape === 'tiles' ? 'list' : d.shape, rows: d.rows, refresh: 'on_open', made: `Copied from “${d.title}”` }, { library: false, show: false });
  }, [def, create]);

  const toLibrary = useCallback((id: string) => setS((p) => {
    const d = p.bidDefs.find((x) => x.id === id);
    if (!d) return p;
    return { ...p, bidDefs: p.bidDefs.filter((x) => x.id !== id), library: [...p.library, { ...d, origin: 'library', made: `${d.made}; saved to the library` }] };
  }), []);

  const deleteDef = useCallback((id: string) => setS((p) => ({
    ...p, library: p.library.filter((x) => x.id !== id), bidDefs: p.bidDefs.filter((x) => x.id !== id),
    layout: { cards: p.layout.cards.filter((c) => c.id !== id), hidden: p.layout.hidden.filter((h) => h !== id) },
  })), []);

  const hide = useCallback((id: string) => edit((l) => ({ cards: l.cards.filter((c) => c.id !== id), hidden: [...l.hidden.filter((h) => h !== id), id] })), []);
  const remove = useCallback((id: string) => edit((l) => ({ cards: l.cards.filter((c) => c.id !== id), hidden: l.hidden.filter((h) => h !== id) })), []);
  const move = useCallback((id: string, step: -1 | 1) => edit((l) => {
    const i = l.cards.findIndex((c) => c.id === id); const j = i + step;
    if (i < 0 || j < 0 || j >= l.cards.length) return l;
    const cards = [...l.cards]; [cards[i], cards[j]] = [cards[j], cards[i]];
    return { ...l, cards };
  }), []);
  const setWidth = useCallback((id: string, w: Width) => edit((l) => ({ ...l, cards: l.cards.map((c) => (c.id === id ? { ...c, width: w } : c)) })), []);
  const setProfile = useCallback((key: string) => {
    const p = PROFILES.find((x) => x.key === key);
    // A profile lays out the shared widgets; the bid's own widgets stay, at the end.
    if (p) setS((st) => {
      const layout = structuredClone(p.layout);
      const own = st.layout.cards.filter((c) => st.bidDefs.some((d) => d.id === c.id) && !layout.cards.some((x) => x.id === c.id));
      return { ...st, profile: key, customized: false, layout: { ...layout, cards: [...layout.cards, ...own] } };
    });
  }, []);
  const dismiss = useCallback((id: string) => setS((p) => ({ ...p, dismissed: [...p.dismissed, id] })), []);
  const reset = useCallback(() => { timers.current.forEach((t) => clearTimeout(t)); timers.current.clear(); setS(fresh()); }, []);

  const value: Widgets = { s, def, allDefs, isStale, shown, ensure, rewrite, add, create, update, copy, toLibrary, deleteDef, hide, remove, move, setWidth, setProfile, dismiss, reset };
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useWidgets(): Widgets {
  const w = useContext(Ctx);
  if (!w) throw new Error('useWidgets outside WidgetsProvider');
  return w;
}
