import { useCallback, useEffect, useRef, useState } from 'react';
import { AlertDialog, DialogContainer, ToastQueue } from '@adobe/react-spectrum';
import { useAssistant } from '../assistant/AssistantContext';
import { useRoute } from '../router';
import { AllItems } from '../outline/AllItems';
import { Centre } from '../outline/Brief';
import { Compose } from '../outline/Compose';
import { OCtx, type Ctl, type LeftTab, type View } from '../outline/ctx';
import { MOCK_INSTRUCTIONS, MOCK_QUESTIONS, cleanTitle, page, partByKey, type Instruction, type Question } from '../outline/data';
import { Inspector } from '../outline/Inspector';
import { MockBar } from '../outline/MockBar';
import { liveHas } from '../outline/replay';
import { useReplay } from '../outline/useReplay';
import { EmptyState } from '../outline/Drafting';
import { Tree } from '../outline/Tree';
import s from '../outline/outline.module.css';

/** The response outline: a link on the left, its content on the right. Two panes, each scrolling on its own; the page never scrolls.
 *  Every item of the old page is still here; the mock adds two open questions and two instructions (outline/data.ts, MOCK ADDITIONS). */
export function OutlinePage() {
  const { query } = useRoute();
  const assistant = useAssistant();
  const first = query.get('part');
  const [mode, setMode] = useState<'brief' | 'all'>('brief');
  const [q, setQ] = useState('');
  const [decided, setDecided] = useState<Ctl['decided']>({});
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [snoozed, setSnoozed] = useState<string[]>([]);
  const [view, setView] = useState<View>(() => (first && partByKey(first) ? { t: 'part', key: first } : { t: 'needs' }));
  const [item, setItem] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [subFlash, setSubFlash] = useState<{ id: string; n: number } | null>(null);
  const [leftTab, setLeftTab] = useState<LeftTab>('left');
  const [instructions, setInstructions] = useState<Instruction[]>(MOCK_INSTRUCTIONS);
  const [clear, setClear] = useState(false);
  const [composer, setComposer] = useState({ open: false, text: '', nonce: 0 });
  const [visual, setVisual] = useState(true);
  const [w, setW] = useState('wide');
  const root = useRef<HTMLDivElement>(null);

  // The live drafting replay (mock only): while it runs, only what has arrived so far counts and shows.
  const rp = useReplay();
  const live = rp.live;
  const liveOn = live.status === 'running' || live.status === 'empty';
  const has = useCallback((label: string) => !liveOn || liveHas(live, label), [liveOn, live]);
  const questions = MOCK_QUESTIONS.filter((x) => !liveOn || (x.finding ? ['left', 'question'].includes(live.findings.find((f) => f.id === x.finding)?.state ?? '') : x.labels.every(has)));
  const needsTotal = questions.filter((x) => !answers[x.id]).length + (liveOn && live.status === 'empty' ? 0 : page.conflicts.filter((c) => !snoozed.includes(c.id)).length)
    + page.left_out.filter((i) => has(i.label) && !decided[i.label]).length + page.not_placed.length;
  const startDrafting = () => { setMode('brief'); setView({ t: 'drafting' }); setItem(null); setComposer((c) => ({ ...c, open: false })); rp.start(); };
  // Opening the page lands on what needs the user; with nothing to handle, on the summary.
  const landed = useRef(false);
  useEffect(() => {
    if (landed.current) return;
    landed.current = true;
    if (needsTotal === 0 && view.t === 'needs') setView({ t: 'summary' });
  }, [needsTotal, view]);

  useEffect(() => {
    const el = root.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setW(e.contentRect.width < 900 ? 'narrow' : 'wide'));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const showBrief = useCallback((v: View, label?: string) => { setMode('brief'); setView(v); setFlash(label ?? null); setItem(null); }, []);
  const key = view.t === 'part' ? view.key : view.t;
  useEffect(() => {
    if (!flash) return;
    const t = window.setTimeout(() => document.getElementById(`item-${flash}`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 60);
    const off = window.setTimeout(() => setFlash(null), 2400);
    return () => { window.clearTimeout(t); window.clearTimeout(off); };
  }, [flash, key]);

  // A sub-section jump: the same scroll-and-flash as an item, to the sub-section's block on the part page.
  const goSub = useCallback((k: string, i: number) => { showBrief({ t: 'part', key: k }); setSubFlash((f) => ({ id: `sub-${k}-${i}`, n: (f?.n ?? 0) + 1 })); }, [showBrief]);
  useEffect(() => {
    if (!subFlash) return;
    const t = window.setTimeout(() => document.getElementById(subFlash.id)?.scrollIntoView({ block: 'start', behavior: 'smooth' }), 60);
    const off = window.setTimeout(() => setSubFlash(null), 2400);
    return () => { window.clearTimeout(t); window.clearTimeout(off); };
  }, [subFlash]);

  const ctl: Ctl = {
    view, setView: (v) => showBrief(v), mode, setMode, q, setQ, item, openItem: setItem,
    goPlace: (k, label) => showBrief(k === 'whole' ? { t: 'whole' } : { t: 'part', key: k }, label),
    flash, goSub, subFlash,
    askAbout: (label) => { assistant.askAbout('durham'); assistant.prefill(`Where is ${label} answered in the response outline, and what should the response say?`); },
    leftTab, setLeftTab,
    decided, decide: (l, v) => setDecided((d) => { const n = { ...d }; if (v) n[l] = v; else delete n[l]; return n; }),
    answers, answer: (qn: Question, o) => setAnswers((a) => { const n = { ...a }; if (o) n[qn.id] = o; else delete n[qn.id]; return n; }),
    snoozed, snooze: (id, on) => setSnoozed((x) => (on ? [...x, id] : x.filter((y) => y !== id))),
    needsTotal,
    instructions,
    withdraw: (id) => setInstructions((x) => x.map((i) => (i.id === id ? { ...i, state: 'withdrawn' } : i))),
    addInstruction: (words) => setInstructions((x) => [...x, { id: `I${x.length + 1}`, words, state: 'applied', reason: '', changed: 'Mock: the real app makes the outline again; nothing changes here.' }]),
    live, liveOn, has, questions,
    visual, setVisual,
    replay: { start: startDrafting, partial: rp.partial, dismiss: () => { rp.dismiss(); if (view.t === 'drafting') setView({ t: 'needs' }); } },
    composer, openComposer: (text) => setComposer((c) => ({ open: true, text, nonce: c.nonce + 1 })), closeComposer: () => setComposer((c) => ({ ...c, open: false })),
  };

  const part = view.t === 'part' ? partByKey(view.key) : undefined;
  const prefill = part ? `In ${cleanTitle(part.title)}: ` : '';
  return (
    <OCtx.Provider value={ctl}>
      <div className={s.page} ref={root} data-w={w} data-live={liveOn || undefined}>
        <Tree />
        <section className={s.pane} aria-label="Content">
          <div className={s.paneHead}>
            <span className={s.grow} />
            <button type="button" className={s.btn} disabled={liveOn && live.status === 'running'} onClick={startDrafting}>{liveOn && live.status === 'running' ? 'Drafting…' : 'Make the outline again'}</button>
            {!liveOn && view.t !== 'instr' && mode === 'brief' && <button type="button" className={s.btn} aria-expanded={composer.open} onClick={() => (composer.open ? ctl.closeComposer() : ctl.openComposer(prefill))}>Change in words</button>}
            <button type="button" className={s.btn} onClick={() => ToastQueue.neutral('Mock: the real app downloads the outline as a Word file', { timeout: 3500 })}>Download</button>
            <button type="button" className={s.btnQuiet} onClick={() => setClear(true)}>Clear the outline</button>
          </div>
          {composer.open && !liveOn && view.t !== 'instr' && mode === 'brief' && <div className={s.composeDock}><Compose key={composer.nonce} initial={composer.text} onDone={ctl.closeComposer} /></div>}
          <div className={s.scroll} key={`${mode}:${key}`}>
            {live.status === 'empty' ? <EmptyState /> : mode === 'brief' ? <div className={s.col}><Centre /></div> : <AllItems />}
          </div>
          <Inspector />
        </section>
        <MockBar rp={rp} />
      </div>
      <DialogContainer onDismiss={() => setClear(false)}>
        {clear && (
          <AlertDialog title="Clear the outline?" variant="destructive" primaryActionLabel="Clear the outline" cancelLabel="Cancel"
            onPrimaryAction={() => ToastQueue.neutral('Mock: nothing was cleared', { timeout: 3500 })}>
            The assistant makes a new outline when you ask for one. Your instructions stay.
          </AlertDialog>
        )}
      </DialogContainer>
    </OCtx.Provider>
  );
}
