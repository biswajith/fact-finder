// What the outline block says in words, kept apart from the drawing so it can be tested.
import type { OutlineOut } from '../api/types';
import { subsWord } from './outlineSubs';

type Part = OutlineOut['parts'][number];
type Question = OutlineOut['questions'][number];
type Conflict = OutlineOut['conflicts'][number];

/** How the buyer's own words or our proposal shape a part: "form", "attachment" or "table" for a part that is not a plain section; "" for a plain one. */
export const kindWord = (p: Part): string => (p.kind && p.kind !== 'section' ? p.kind : '');

/** The small facts shown beside a part's title, in order: its kind, "proposed", "returned as <file>", its number of items
 * answered in full, how many are only mentioned there (when any), and how many sub-sections it is split into (when it is). */
export function partNotes(p: Part, subsections = 0): string[] {
  const out: string[] = [];
  if (kindWord(p)) out.push(kindWord(p));
  if (p.proposed) out.push('proposed');
  if (p.returned_as.length) out.push(`returned as ${p.returned_as.join(', ')}`);
  out.push(`${p.items} ${p.items === 1 ? 'item' : 'items'}`);
  if (p.mentioned) out.push(`${p.mentioned} mentioned`);
  if (subsections > 0) out.push(subsWord(subsections));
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

/** The lines that explain an open question, in order: what was found, the buyer's words (each quoted) and why it is open. An
 * empty one is left out, so a question of an outline made before these existed has none. */
export function questionAbout(q: Question): { label: string; text: string }[] {
  const lines = [
    { label: 'What was found', text: q.found },
    { label: "The buyer's words", text: q.buyer_words.map((w) => `"${w}"`).join('; ') },
    { label: 'Why it is open', text: q.why_open },
  ];
  return lines.filter((l) => l.text);
}

/** An option as the card draws it: its key, its text, and what choosing it does to the outline when it changes it. */
export const optionOf = (o: Question['options'][number]): { id: string; label: string; detail?: string } =>
  (o.changes && o.did ? { id: o.key, label: o.label, detail: o.did } : { id: o.key, label: o.label });

/** "R1, R2 in Pricing schedule, Cover letter: <title>"; a conflict from our own records says only "in an open conflict". A
 * part is named by its title, or by its key when the outline has no such part (the whole response, a group). */
export function conflictLine(c: Conflict, parts: { key: string; title: string }[]): string {
  const names = c.parts.map((k) => parts.find((p) => p.key === k)?.title ?? k);
  const where = names.length ? `${c.labels.join(', ')} in ${names.join(', ')}` : c.labels.join(', ');
  return `${where}: ${c.internal ? 'in an open conflict' : c.title}`;
}

/** The Conflicts page opened on conflict `id` of `bid`. */
export const conflictLink = (bid: string, id: string): string => `/bids/${bid}/conflicts?id=${encodeURIComponent(id)}`;
