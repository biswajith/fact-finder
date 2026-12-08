import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react';
import { ToastQueue } from '@adobe/react-spectrum';
import { useRoute } from '../router';
import { allBids, bidById, isRead, namesOf } from './bids';
import { ALWAYS, applyOp, initialOverview, move, ORDERS, type CardKey, type Op, type Overview, type Role } from './overviewData';
import { reply, uid, type Msg } from './scripts';

const MAX_BIDS = 5;
const FLASH: Record<Op, CardKey> = { 'hide-scoring': 'scoring', 'dates-first': 'dates', 'add-insurance': 'insuranceAll', 'add-changed': 'whatChanged' };

interface Prev { overview?: Overview }
interface Ctx {
  open: boolean; setOpen: (v: boolean) => void;
  paletteOpen: boolean; setPaletteOpen: (v: boolean) => void;
  chips: string[]; lockedId?: string; max: number;
  addBid: (id: string) => void; removeBid: (id: string) => void; askAbout: (id: string) => void; focusBids: (ids: string[]) => void; openBid: (id: string) => void;
  /** Put these bids in the chat and ask at once (the home briefing's buttons). */
  ask: (ids: string[], text: string) => void;
  /** Put a question in the message box without sending it, and open the chat. */
  prefill: (text: string) => void;
  draft: string; setDraft: (t: string) => void; focusTick: number;
  msgs: Msg[]; send: (text: string) => void; busy: boolean; clear: () => void;
  /** A reply that has finished appearing is drawn at once when the transcript is drawn again. */
  done: Record<string, true>; finish: (id: string) => void;
  /** On the home page: the conversation has taken over the main stage. */
  conversing: boolean; goHome: () => void;
  approve: (id: string) => void; decline: (id: string) => void; undo: (id: string) => void;
  overview: Overview; flash: { key: CardKey; n: number } | null;
  planSeen: boolean; setPlanSeen: (v: boolean) => void;
  setRole: (r: Role) => void; setStandard: (v: boolean) => void;
  hideCard: (k: CardKey) => void; showCard: (k: CardKey) => void; moveCard: (k: CardKey, dir: -1 | 1) => void;
  triggerSuggestion: () => void; answerSuggestion: (add: boolean) => void;
}

const C = createContext<Ctx | null>(null);
export const useAssistant = () => {
  const c = useContext(C);
  if (!c) throw new Error('useAssistant outside AssistantProvider');
  return c;
};

/** Shared by the home page, the dock in every bid and the planned Overview: whether the chat is open, its bids, its transcript and the layout it changes. */
export function AssistantProvider({ children }: { children: ReactNode }) {
  const { path, query, go } = useRoute();
  const parts = path.split('/').filter(Boolean);
  const atHome = path === '/';
  const lockedId = parts[0] === 'bids' && allBids.some((b) => b.bid_id === parts[1]) ? parts[1] : undefined;
  const max = Number(query.get('maxbids')) || MAX_BIDS;

  const [open, setOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [extra, setExtra] = useState<string[]>([]);
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [done, setDone] = useState<Record<string, true>>({});
  const [draft, setDraft] = useState('');
  const [focusTick, setFocusTick] = useState(0);
  const [backHome, setBackHome] = useState(false);
  const [overview, setOverview] = useState<Overview>(() => initialOverview());
  const [prevs, setPrevs] = useState<Record<string, Prev>>({});
  const [flash, setFlash] = useState<{ key: CardKey; n: number } | null>(null);
  const [planSeen, setPlanSeen] = useState(false);

  const chips = useMemo(() => (lockedId ? [lockedId, ...extra.filter((x) => x !== lockedId)] : extra), [lockedId, extra]);
  const key = chips.join(',');
  const last = useRef(key);
  useEffect(() => {
    if (last.current === key) return;
    last.current = key;
    const divider: Msg = { id: uid(), kind: 'divider', text: chips.length ? `Now about ${namesOf(chips)}` : 'Now about all your narrative proposals' };
    setMsgs((m) => {
      if (!m.some((x) => x.kind === 'user')) return m;
      return m[m.length - 1]?.kind === 'divider' ? [...m.slice(0, -1), divider] : [...m, divider];
    });
  }, [key, chips]);

  // Ctrl+K or Cmd+K opens the command palette from anywhere.
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); setPaletteOpen((v) => !v); }
    };
    window.addEventListener('keydown', on);
    return () => window.removeEventListener('keydown', on);
  }, []);

  const flashCard = useCallback((k: CardKey) => {
    const n = Date.now();
    setFlash({ key: k, n });
    window.setTimeout(() => setFlash((f) => (f?.n === n ? null : f)), 2200);
  }, []);

  const addBid = useCallback((id: string) => {
    if (!isRead(id)) return;
    setExtra((e) => (e.includes(id) || id === lockedId ? e : [...e, id]));
  }, [lockedId]);
  const removeBid = useCallback((id: string) => setExtra((e) => e.filter((x) => x !== id)), []);
  const askAbout = useCallback((id: string) => { setExtra([id]); if (!atHome) setOpen(true); setFocusTick((t) => t + 1); }, [atHome]);
  /** Put several bids in the chat at once and open it (the Bids list's "Ask about these"). */
  const focusBids = useCallback((ids: string[]) => { setExtra(ids); if (!atHome) setOpen(true); setFocusTick((t) => t + 1); }, [atHome]);
  /** Only Durham (read) and Transit Hub CCTV (its documents) have pages; every other bid is a mock row. */
  const openBid = useCallback((id: string) => {
    if (bidById(id)?.mock) { ToastQueue.neutral('Mock: only Durham opens', { timeout: 3500 }); return; }
    setExtra([]);
    go(isRead(id) ? `/bids/${id}` : `/bids/${id}/intake`);
  }, [go]);
  const prefill = useCallback((text: string) => { setDraft(text); if (!atHome) setOpen(true); setFocusTick((t) => t + 1); }, [atHome]);

  const post = useCallback((text: string, ctx: string[], divider?: string) => {
    const t = text.trim();
    if (!t) return;
    setBackHome(false);
    const bot = reply(t, ctx);
    setMsgs((m) => [...m, ...(divider ? [{ id: uid(), kind: 'divider' as const, text: divider }] : []), { id: uid(), kind: 'user', text: t }, ...bot]);
  }, []);
  const send = useCallback((text: string) => { post(text, chips); setDraft(''); }, [post, chips]);
  const ask = useCallback((ids: string[], text: string) => {
    const hadChat = msgs.some((m) => m.kind === 'user');
    const same = ids.join(',') === key;
    last.current = ids.join(',');
    setExtra(ids);
    post(text, ids, hadChat && !same ? `Now about ${namesOf(ids)}` : undefined);
  }, [msgs, key, post]);
  const clear = useCallback(() => { setMsgs([]); setDone({}); setBackHome(false); }, []);
  const finish = useCallback((id: string) => setDone((d) => (d[id] ? d : { ...d, [id]: true })), []);
  const busy = msgs.some((m) => (m.kind === 'bot' || m.kind === 'plan') && !done[m.id]);
  const conversing = atHome && !backHome && msgs.some((m) => m.kind === 'user');

  const setStatus = (id: string, status: 'yes' | 'no' | 'undone') =>
    setMsgs((m) => m.map((x) => (x.id === id && x.kind === 'plan' ? { ...x, status } : x)));
  const approve = (id: string) => {
    const m = msgs.find((x) => x.id === id);
    if (m?.kind !== 'plan') return;
    if (m.action.kind === 'overview') {
      setPrevs((p) => ({ ...p, [id]: { overview } }));
      setOverview(applyOp(overview, m.action.op));
      flashCard(FLASH[m.action.op]);
    }
    setStatus(id, 'yes');
  };
  const decline = (id: string) => setStatus(id, 'no');
  const undo = (id: string) => {
    const prev = prevs[id]?.overview;
    if (prev) setOverview(prev);
    setStatus(id, 'undone');
  };

  const setRole = (role: Role) => setOverview((o) => (o.arranged ? o : { ...o, role, order: [...ORDERS[role]], hidden: [] }));
  const setStandard = (standard: boolean) => setOverview((o) => ({ ...o, standard }));
  const hideCard = (k: CardKey) => setOverview((o) => (ALWAYS.includes(k) || o.hidden.includes(k) ? o : { ...o, hidden: [...o.hidden, k], arranged: true }));
  const showCard = (k: CardKey) => setOverview((o) => ({ ...o, hidden: o.hidden.filter((x) => x !== k), arranged: true }));
  const moveCard = (k: CardKey, dir: -1 | 1) => setOverview((o) => move(o, k, dir));
  const triggerSuggestion = () => setOverview((o) => (o.arranged && o.suggestion !== 'added' ? { ...o, suggestion: 'shown' } : o));
  const answerSuggestion = (add: boolean) => {
    setOverview((o) => (add ? { ...applyOp(o, 'add-changed'), suggestion: 'added' } : { ...o, suggestion: 'dismissed' }));
    if (add) flashCard('whatChanged');
  };

  const value: Ctx = {
    open, setOpen, paletteOpen, setPaletteOpen, chips, lockedId, max, addBid, removeBid, askAbout, focusBids, openBid, ask, prefill, draft, setDraft, focusTick,
    msgs, send, busy, clear, done, finish, conversing, goHome: () => setBackHome(true), approve, decline, undo, overview, flash, planSeen, setPlanSeen,
    setRole, setStandard, hideCard, showCard, moveCard, triggerSuggestion, answerSuggestion,
  };
  return <C.Provider value={value}>{children}</C.Provider>;
}
