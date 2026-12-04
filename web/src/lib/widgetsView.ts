// What the Overview's widget cards say, worked out without React (docs/overview-widgets-proposal.md).
import type { Widget, WidgetPreview } from '../api/types';

type Sources = WidgetPreview['sources'];

/** Where the facts come from, as a reader says it: "12 from the RFP and addenda, 2 from the call". */
export const sourcesText = (sources: Sources): string => sources.map((s) => `${s.count} from ${s.label}`).join(', ');

/** "Uses 16 facts: 12 from the RFP and addenda, 4 from our notes". */
export function usesText(count: number, sources: Sources): string {
  const n = `Uses ${count} ${count === 1 ? 'fact' : 'facts'}`;
  return count && sources.length ? `${n}: ${sourcesText(sources)}` : n;
}

export const REFRESH_LABEL: Record<Widget['refresh'], string> = {
  on_open: 'When first shown, then when out of date',
  by_hand: 'Only when asked',
};

export const ORIGIN_LABEL: Record<Widget['origin'], string> = { bid: 'This bid', library: 'Library' };

/** A widget written when it is first shown: one with nothing written, or out of date, and nothing failing. A widget written
 * only when asked, a chart pinned from the chat, or one whose last write failed is left as it is. */
export const wantsWriting = (w: Widget): boolean =>
  w.shape === 'writeup' && w.refresh === 'on_open' && !w.writing && !w.error && (!w.writeup_id || w.stale);

/** The widget pinned from a chat block, if there is one. */
export const pinnedFrom = (widgets: Widget[], storedId: string): Widget | undefined => widgets.find((w) => w.pinned_from === storedId);

/** What a card says while the layout is edited. */
export function widgetPreview(w: Widget): string {
  if (w.writing) return 'Being written';
  if (!w.writeup_id && !w.chart_id) return 'Not written yet';
  return `${w.shape === 'chart' ? 'A chart' : 'A summary'} from ${w.fact_count} ${w.fact_count === 1 ? 'fact' : 'facts'}`;
}

/** A draft as a trial write-up of it was written: what it asks for and the facts it uses. The title takes no part. */
export const triedAs = (about: string, scope: object): string => JSON.stringify([about.trim(), scope]);

/** The trial write-up a draft can keep: the last one, while what it asks for and its facts are as they were tried. */
export const keptTry = (tried: { id: string; as: string } | undefined, about: string, scope: object): string =>
  tried && tried.as === triedAs(about, scope) ? tried.id : '';
