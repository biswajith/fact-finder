import { createContext, useContext } from 'react';
import type { Instruction, Question } from './data';
import type { LiveState } from './replay';

export type View = { t: 'needs' } | { t: 'summary' } | { t: 'instr' } | { t: 'part'; key: string } | { t: 'whole' } | { t: 'sending' } | { t: 'left' } | { t: 'drafting' };
export type LeftTab = 'left' | 'none' | 'not' | 'placed';

/** What every piece of the outline page shares: the open view, the open item, and the answers given in the mock. */
export interface Ctl {
  view: View; setView: (v: View) => void;
  mode: 'brief' | 'all'; setMode: (m: 'brief' | 'all') => void;
  /** The find box of the left pane: it finds parts and items in the brief, and filters the table in All items. */
  q: string; setQ: (q: string) => void;
  item: string | null; openItem: (label: string | null) => void;
  /** Jump to the part (or the whole response) that holds an item and flash its row. */
  goPlace: (key: string, label?: string) => void;
  flash: string | null;
  askAbout: (label: string) => void;
  leftTab: LeftTab; setLeftTab: (t: LeftTab) => void;
  decided: Record<string, 'kept' | 'back'>; decide: (label: string, v: 'kept' | 'back' | null) => void;
  answers: Record<string, string>; answer: (q: Question, option: string | null) => void;
  snoozed: string[]; snooze: (id: string, on: boolean) => void;
  needsTotal: number;
  instructions: Instruction[]; withdraw: (id: string) => void; addInstruction: (words: string) => void;
  /** The "change in words" box in the header of the right pane; `nonce` makes a new box each time it is opened. */
  /** MOCK: the live drafting replay. `liveOn` is true while the outline is being drafted (the stored outline is then hidden). */
  live: LiveState; liveOn: boolean; has: (label: string) => boolean; questions: Question[];
  replay: { start: () => void; partial: (keys: string[]) => void; dismiss: () => void };
  composer: { open: boolean; text: string; nonce: number }; openComposer: (text: string) => void; closeComposer: () => void;
}

export const OCtx = createContext<Ctl | null>(null);
export function useO(): Ctl {
  const c = useContext(OCtx);
  if (!c) throw new Error('useO outside the outline page');
  return c;
}
