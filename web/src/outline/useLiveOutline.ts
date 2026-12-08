// The outline the page draws, live: the stored outline with the build events of the running turn folded in (lib/outlineLive.ts), the
// parts whose item count changed marked for a moment, and what the run itself says (its steps, its checks, how far it has got).
import { useEffect, useMemo, useState } from 'react';
import type { OutlinePage } from '../api/types';
import { currentLine, type Pending } from '../lib/chatStream';
import { currentFinding, type BuildCounts, type BuildFinding, type OutlineDraft } from '../lib/outlineBuild';
import { countChanges, liveFrom, runFacts, withFlash, type LiveState, type RunFacts } from '../lib/outlineLive';
import { outlineProgress, type OutlineProgress } from '../lib/outlineProgress';

/** How long a part that changed stays marked. */
const FLASH_MS = 1600;

/** The turn that is running and what it says about the outline's making. */
export interface Run {
  pending: Pending;
  draft: OutlineDraft | null;
  facts: RunFacts;
  progress: OutlineProgress;
  /** Whether the turn works on the outline (it sent build events or step lines), not any chat turn. */
  outline: boolean;
  findings: BuildFinding[];
  /** The finding being fixed now. */
  current: BuildFinding | undefined;
  /** The findings that ask the user (questions, and what was left). */
  asking: BuildFinding[];
  /** "Step 3 of 5 · Placing each requirement in a part"; for a run with no steps the line it says now; "" before either. */
  step: string;
  placed: number;
  total: number;
}

/** The step the run is in, in words. */
export function stepLine(p: OutlineProgress): string {
  const s = p.steps[p.steps.length - 1];
  return s ? `Step ${s.k} of ${s.n} · ${s.name}` : '';
}

/** How many items the buyer asks for, once the documents are read. */
const totalOf = (c: BuildCounts | null | undefined): number => (c ? c.requirements + c.gates + c.criteria + c.rules : 0);

export function runOf(pending: Pending): Run {
  const progress = outlineProgress(pending.progress.map((l) => l.text), currentLine(pending) !== null);
  const draft = pending.build;
  const findings = draft?.findings ?? [];
  const c = draft?.counts;
  return {
    pending, draft, facts: runFacts(progress), progress, outline: draft !== null || pending.progress.length > 0, findings, current: currentFinding(findings),
    asking: findings.filter((f) => f.state === 'question' || f.state === 'left'), step: stepLine(progress) || currentLine(pending)?.text || '',
    placed: draft?.items.length ?? 0, total: totalOf(c),
  };
}

/** The outline to draw and the run behind it: null when no turn is running, or when the turn that runs is not about the outline (a chat
 *  about a fact). `stored` is null for a bid with no outline yet, whose first turn is the one that makes it. */
export function useLiveOutline(stored: OutlinePage | null | undefined, pending: Pending | null): { o: LiveState; run: Run | null } {
  const run = useMemo(() => { const r = pending ? runOf(pending) : null; return r && (r.outline || !stored) ? r : null; }, [pending, stored]);
  const core = useMemo(() => liveFrom(stored ?? null, run?.draft ?? null, run?.facts), [stored, run]);
  const [seen, setSeen] = useState<LiveState | null>(null);
  const [flash, setFlash] = useState<string[]>([]);
  if (core !== seen) {
    setSeen(core);
    const changed = countChanges(seen, core).filter((k) => !flash.includes(k));
    if (changed.length) setFlash([...flash, ...changed]);
  }
  useEffect(() => {
    if (!flash.length) return;
    const t = window.setTimeout(() => setFlash([]), FLASH_MS);
    return () => window.clearTimeout(t);
  }, [flash]);
  const o = useMemo(() => withFlash(core, flash), [core, flash]);
  return { o, run };
}
