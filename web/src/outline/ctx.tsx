// What every piece of the outline page shares: the outline as it is drawn, the open view, the open item, and how to go to a place.
import { createContext, useContext } from 'react';
import type { LiveState } from '../lib/outlineLive';
import type { Entry, View } from '../lib/outlinePageView';
import type { OutlineChat } from './ChangeBox';
import type { Run } from './useLiveOutline';

export interface Ctl {
  bid: string;
  o: LiveState;
  /** Every item by label, where it sits. */
  index: Map<string, Entry>;
  /** The number of each section among the sections. */
  numbers: Record<string, number>;
  /** The labels an open conflict touches. */
  conflicted: Set<string>;
  view: View;
  /** The last view that was not All items: where "Brief" goes back to. */
  brief: View;
  go: (v: View) => void;
  /** The find box of the nav: it finds parts and items in the brief and filters the table of All items. */
  q: string;
  setQ: (q: string) => void;
  /** The item whose drawer is open. */
  item: string | null;
  openItem: (label: string | null) => void;
  /** Goes to the part (or the whole response) at a place key and flashes the row of `label` there. */
  goPlace: (key: string, label?: string) => void;
  /** The label whose row flashes now. */
  flash: string | null;
  /** Opens a part and scrolls to one of its sub-sections (the element `sub-<part>-<i>`), flashing it. */
  goSub: (key: string, i: number) => void;
  subFlash: { id: string; n: number } | null;
  askAbout: (label: string) => void;
  chat: OutlineChat;
  /** The turn that is making or changing the outline now, null when none is. */
  run: Run | null;
  /** Why the outline cannot be changed now ("" when it can). */
  blocked: string;
  /** What the box to change the outline in words starts with; a new `nonce` makes a new box. */
  composer: { text: string; nonce: number };
  /** Opens "Your instructions" with the box to change the outline in words filled with `text`. */
  openComposer: (text: string) => void;
}

export const OCtx = createContext<Ctl | null>(null);

export function useO(): Ctl {
  const c = useContext(OCtx);
  if (!c) throw new Error('useO is used outside the outline page');
  return c;
}
