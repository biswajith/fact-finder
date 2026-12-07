// What the outline block says in words, kept apart from the drawing so it can be tested.
import type { OutlineOut } from '../api/types';

type Part = OutlineOut['parts'][number];

/** How the buyer's own words or our proposal shape a part: "form", "attachment" or "table" for a part that is not a plain section; "" for a plain one. */
export const kindWord = (p: Part): string => (p.kind && p.kind !== 'section' ? p.kind : '');

/** The small facts shown beside a part's title, in order: its kind, "proposed", "returned as <file>", and its number of items. */
export function partNotes(p: Part): string[] {
  const out: string[] = [];
  if (kindWord(p)) out.push(kindWord(p));
  if (p.proposed) out.push('proposed');
  if (p.returned_as.length) out.push(`returned as ${p.returned_as.join(', ')}`);
  out.push(`${p.items} ${p.items === 1 ? 'item' : 'items'}`);
  return out;
}

/** "142 items · 3 left out · 5 for sending · 0 not placed", leaving out a zero count other than the items. */
export function countsLine(c: OutlineOut['counts']): string {
  const out = [`${c.items} ${c.items === 1 ? 'item' : 'items'}`];
  if (c.left_out) out.push(`${c.left_out} left out`);
  if (c.sending) out.push(`${c.sending} for sending`);
  if (c.not_placed) out.push(`${c.not_placed} not placed`);
  return out.join(' · ');
}
