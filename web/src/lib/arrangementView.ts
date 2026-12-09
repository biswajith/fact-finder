// What the arrangement bar on the Overview says, worked out from the server's view of the arrangement (no React).
import type { ArrangementSuggestion, ArrangementWhy, OverviewArrangement } from '../api/types';

const ROLE_NAMES: Record<string, string> = { bid_manager: 'Bid manager', bid_writer: 'Bid writer' };

/** A role as a button says it: "Bid manager". */
export const roleName = (role: string): string => ROLE_NAMES[role] ?? (role ? role[0].toUpperCase() + role.slice(1).replaceAll('_', ' ') : '');

/** The reader as a sentence says it: "a bid manager". */
export const readerOf = (role: string): string => `a ${roleName(role).toLowerCase()}`;

/** What the order of the cards puts first for a role, as the Why popover says it. */
const ORDER_LINE: Record<string, string> = {
  bid_manager: 'Gates, submission and key dates first.',
  bid_writer: 'Requirements and the buyer first.',
};

export interface Bar {
  /** The bar shows only for a bid the assistant laid out. */
  visible: boolean;
  /** The line under the bar's title. */
  byline: string;
  /** Why "Read as" cannot change; empty when it can. */
  roleLocked: string;
  /** The button beside Why these cards. */
  standardLabel: string;
  /** What the reader is told once the Overview is theirs; empty before. */
  banner: string;
  /** The one-click way back to the assistant's layout, on an Overview the reader arranged; empty otherwise. */
  wayBack: string;
}

export const BACK_LABEL = 'Back to the assistant’s layout';

const ARRANGED = 'You arranged this Overview. The assistant will only suggest changes now.';

/** The bar's state from the view: planned or not, the standard Overview shown, or the Overview arranged by the reader. */
export function barOf(a: OverviewArrangement | undefined): Bar {
  if (!a?.planned) return { visible: false, byline: '', roleLocked: '', standardLabel: '', banner: '', wayBack: '' };
  const arranged = a.arranged_by_reader;
  const own = arranged && !a.standard; // the reader's order is shown
  return {
    visible: true,
    byline: a.standard ? 'Showing the standard Overview. The assistant’s layout is kept.' : `Laid out for this bid by the assistant, for ${readerOf(a.role)}`,
    roleLocked: a.standard ? 'The standard Overview has no order for a role.' : arranged ? `You arranged this Overview, so its order is yours. “${BACK_LABEL}” gives the role back; your own order is not kept.` : '',
    standardLabel: a.standard ? BACK_LABEL : 'Show the standard Overview',
    banner: own ? ARRANGED : '',
    wayBack: own ? BACK_LABEL : '',
  };
}

export interface WhyRow { key: string; title: string; kind: string; text: string }
export interface WhyList {
  /** One row per card, kept first, then added, then the library's, then the ones left off. */
  rows: WhyRow[];
  /** Cards on the Overview the reader added after it was laid out: they have no reason of the assistant's. */
  byYou: { key: string; title: string }[];
  /** How the role orders the cards. */
  order: string;
}

const KIND_ORDER = ['kept', 'added', 'library', 'left_off'];

/** The reasons of the Why popover, grouped; `shown` are the cards now on the Overview (key and title) and `planned` the
 * widgets the assistant made: a shown card with neither a reason nor the assistant's hand was added by the reader. */
export function whyOf(a: Pick<OverviewArrangement, 'why' | 'role'>, shown: { key: string; title: string; widget: boolean; planned: boolean }[]): WhyList {
  const rank = (k: string) => { const i = KIND_ORDER.indexOf(k); return i < 0 ? KIND_ORDER.length : i; };
  const rows = a.why.map((w): WhyRow => ({ key: w.key, title: w.title, kind: w.kind, text: w.text }))
    .map((r, i) => ({ r, i })).sort((x, y) => rank(x.r.kind) - rank(y.r.kind) || x.i - y.i).map((x) => x.r);
  const told = new Set(a.why.map((w) => w.key));
  const byYou = shown.filter((c) => c.widget && !c.planned && !told.has(c.key)).map(({ key, title }) => ({ key, title }));
  return { rows, byYou, order: ORDER_LINE[a.role] ?? '' };
}

/** A why line's words with the card's name first, as "Scoring: kept, the method was read": most lines start with the
 * name already ("Scoring left off: ..."). */
export function whyText(w: Pick<ArrangementWhy, 'title' | 'text'>): { lead: string; rest: string } {
  if (w.title && w.text.startsWith(w.title)) return { lead: w.title, rest: w.text.slice(w.title.length) };
  return { lead: w.title, rest: w.title ? `: ${w.text}` : w.text };
}

/** The name of a kind of reason, for the row's small label. */
export const WHY_KIND: Record<string, string> = { kept: 'Kept', added: 'Added', library: 'From the library', left_off: 'Left off' };

/** The words on a suggestion's buttons: what Add does, and what it is for a screen reader. */
export const suggestionAddLabel = (s: Pick<ArrangementSuggestion, 'kind' | 'title'>): string => `${s.kind === 'show' ? 'Show' : 'Add'} ${s.title}`;
export const suggestionDeclineLabel = (s: Pick<ArrangementSuggestion, 'title'>): string => `No thanks, leave ${s.title} off`;

/** The cards the assistant made or picked: a planned widget, or a library widget its plan lists as added from the library. */
export function addedByAssistant(w: { id: string; planned: string }, why: Pick<ArrangementWhy, 'key' | 'kind'>[]): boolean {
  return w.planned !== '' || why.some((x) => x.key === w.id && x.kind === 'library');
}

type Lockable = Pick<OverviewArrangement, 'planned' | 'standard' | 'locked'>;

/** The cards that may not be hidden: only on a bid the assistant laid out and while its layout is shown. */
export const lockedKeys = (a: Lockable | undefined): readonly string[] => (a?.planned && !a.standard ? a.locked : []);

export const isLocked = (a: Lockable | undefined, key: string): boolean => lockedKeys(a).includes(key);

/** Why a locked card has no Hide. */
export const LOCKED_REASON = 'Always shown: the assistant keeps the gates, the submission and the key dates on the Overview. Show the standard Overview to hide it.';
