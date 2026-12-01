// The intake wizard's own state: which step is open, the accuracy chosen and the job once reading has started. Server
// state (the bid, its documents) is not here; it is the queries'.
import type { StepKey } from './intakeView';

export interface Wizard { step: StepKey; votes: number; jobId: string | null }

export type WizardAction =
  | { type: 'go'; step: StepKey }
  | { type: 'votes'; votes: number }
  | { type: 'started'; jobId: string }
  | { type: 'lost'; step: StepKey };

export const startWizard = (step: StepKey, jobId: string | null): Wizard => ({ step, votes: 3, jobId });

export function wizardReducer(w: Wizard, a: WizardAction): Wizard {
  switch (a.type) {
    case 'go': return { ...w, step: a.step };
    case 'votes': return { ...w, votes: a.votes };
    case 'started': return { ...w, step: 'run', jobId: a.jobId };
    case 'lost': return { ...w, step: a.step, jobId: null };
  }
}

/** The job of a bid's reading is remembered for the tab, so a reload goes back to the run screen. */
const jobKey = (bidId: string): string => `fact-extractor.job.${bidId}`;

export function rememberedJob(bidId: string, store: Pick<Storage, 'getItem'> | null = browserStore()): string | null {
  try {
    return store?.getItem(jobKey(bidId)) || null;
  } catch {
    return null;
  }
}

export function rememberJob(bidId: string, jobId: string | null, store: Pick<Storage, 'setItem' | 'removeItem'> | null = browserStore()): void {
  try {
    if (jobId) store?.setItem(jobKey(bidId), jobId);
    else store?.removeItem(jobKey(bidId));
  } catch {
    /* storage unavailable: the run screen is simply not remembered */
  }
}

function browserStore(): Storage | null {
  try {
    return typeof window === 'undefined' ? null : window.sessionStorage;
  } catch {
    return null;
  }
}
