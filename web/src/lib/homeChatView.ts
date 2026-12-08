// What the Bids-page chat shows, decided from data: the divider between topics, the work line, the starters, the mode line, and
// the rules of the bid picker (who may be added, in which order they are listed). No React here.
import type { ToolStep } from './chatEvents';

/** The most bids one conversation may be about. */
export const MAX_CONTEXT = 5;

/** The row of the Bids list the chat needs. */
export interface PickBid { bid_id: string; name: string; customer: string; state: 'documents' | 'reading' | 'ready'; pinned: boolean; modified: string }

/** A tool step of the home chat: the bid chat's, with the bid the lookup was made in. */
export type HomeStep = ToolStep & { bid?: string };

export const sameContext = (a: readonly string[], b: readonly string[]): boolean => a.length === b.length && a.every((x) => b.includes(x));

/** "Durham", "Durham and Caldera", "Durham, Caldera and Hale". */
export function namesOf(names: string[]): string {
  return names.length <= 1 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

/** The line that starts a new topic: shown before a message whose bids differ from the message before it. Null for the first message
 *  and for one with the same bids. */
export function dividerBefore(messages: { context?: string[] }[], i: number, nameOf: (id: string) => string): string | null {
  if (i === 0) return null;
  const now = messages[i].context ?? [];
  if (sameContext(now, messages[i - 1].context ?? [])) return null;
  return now.length === 0 ? 'Now about all your narrative proposals' : `Now about ${namesOf(now.map(nameOf))}`;
}

/** "Looked in Durham and Caldera · 14 lookups": the bids the lookups were made in and how many there were. Null with no lookups. */
export function workLine(steps: HomeStep[], nameOf: (id: string) => string, running = false): string | null {
  if (steps.length === 0) return null;
  const bids = [...new Set(steps.flatMap((s) => (s.bid ? [s.bid] : [])))];
  const n = steps.length;
  const failed = steps.filter((s) => !s.ok).length;
  const where = bids.length ? `${running ? 'Looking' : 'Looked'} in ${namesOf(bids.map(nameOf))}` : `${running ? 'Looking' : 'Looked'} through your narrative proposals`;
  return `${where} · ${n} ${n === 1 ? 'lookup' : 'lookups'}${failed ? ` · ${failed} failed` : ''}`;
}

export function startersFor(n: number): string[] {
  if (n === 0) return ["What's due in the next month?", 'Which bids still have open conflicts?', 'Which bids are ready for go/no-go?'];
  return n === 1 ? ['When are proposals due and how do we send them?'] : ['When are proposals due and how do we send them?', 'Compare payment terms and insurance levels'];
}

export function modeLine(names: string[]): string {
  if (names.length === 0) return 'Questions across all your narrative proposals · read only';
  return names.length === 1 ? `Looks up ${names[0]} · read only` : 'Compares narrative proposals · read only';
}

export function placeholderFor(names: string[]): string {
  return names.length === 0 ? 'Ask, or type @ to add a narrative proposal' : `Ask about ${namesOf(names)}, or type @ to add a narrative proposal`;
}

export const LIMIT_MESSAGE = `Up to ${MAX_CONTEXT} narrative proposals at once: each one adds its own lookups.`;

/** Why a bid cannot be added now, or null when it can. */
export function refusal(bid: PickBid, context: readonly string[]): string | null {
  if (bid.state === 'reading') return 'Still being read';
  if (context.includes(bid.bid_id)) return 'Already in the chat';
  return context.length >= MAX_CONTEXT ? LIMIT_MESSAGE : null;
}

/** The message shown in the bar when a bid was refused (the row says the short reason, the bar says it whole). */
export const refusalMessage = (bid: PickBid, context: readonly string[]): string | null => {
  const why = refusal(bid, context);
  return why === 'Still being read' ? `${bid.name} is still being read` : why === 'Already in the chat' ? null : why;
};

export type PickGroup = 'Pinned' | 'Recent' | 'All';
export interface PickRow { group: PickGroup; bid: PickBid }

const RECENT = 3;
const byName = (a: PickBid, b: PickBid) => a.name.localeCompare(b.name);

/** The bids to pick from: pinned first, then the most recently changed few, then the rest by name. A bid is listed once. `query` keeps
 *  those whose name or customer contains it. */
export function rankForPicker(bids: PickBid[], query: string): PickRow[] {
  const q = query.trim().toLowerCase();
  const pinned = bids.filter((b) => b.pinned).sort(byName);
  const recent = bids.filter((b) => !b.pinned).sort((a, b) => b.modified.localeCompare(a.modified)).slice(0, RECENT);
  const shown = new Set([...pinned, ...recent].map((b) => b.bid_id));
  const rest = bids.filter((b) => !shown.has(b.bid_id)).sort(byName);
  const rows: PickRow[] = [
    ...pinned.map((bid) => ({ group: 'Pinned' as const, bid })),
    ...recent.map((bid) => ({ group: 'Recent' as const, bid })),
    ...rest.map((bid) => ({ group: 'All' as const, bid })),
  ];
  return q ? rows.filter((r) => `${r.bid.name} ${r.bid.customer}`.toLowerCase().includes(q)) : rows;
}

/** What follows an `@` at the end of the draft (a name being typed), or null when the draft does not end in one. */
export const mentionOf = (draft: string): string | null => /(^|\s)@(\S*)$/.exec(draft)?.[2] ?? null;

/** The draft without the `@name` being typed. */
export const withoutMention = (draft: string): string => draft.replace(/(^|\s)@\S*$/, '$1');

export interface Asked { context: string[]; notice: string }

/** The bids an "Ask about these" sets: each once, only bids the list has, none still being read, at most five. `notice` says what was left out. */
export function askedContext(ids: string[], bids: PickBid[]): Asked {
  const out: string[] = [];
  const left: string[] = [];
  let full = false;
  for (const id of new Set(ids)) {
    const b = bids.find((x) => x.bid_id === id);
    if (!b) continue;
    if (b.state === 'reading') left.push(`${b.name} is still being read`);
    else if (out.length >= MAX_CONTEXT) full = true;
    else out.push(id);
  }
  const notice = [...left, ...(full ? [LIMIT_MESSAGE] : [])].join('. ');
  return { context: out, notice };
}
