// What the outline block says in words, kept apart from the drawing so it can be tested.
import type { OutlineOut } from '../api/types';

type Question = OutlineOut['questions'][number];
type Conflict = OutlineOut['conflicts'][number];

/** "142 items · 3 left out · 5 for sending · 0 not placed", leaving out a zero count other than the items. */
export function countsLine(c: OutlineOut['counts']): string {
  const out = [`${c.items} ${c.items === 1 ? 'item' : 'items'}`];
  if (c.left_out) out.push(`${c.left_out} left out`);
  if (c.sending) out.push(`${c.sending} for sending`);
  if (c.not_placed) out.push(`${c.not_placed} not placed`);
  return out.join(' · ');
}

/** The counts line of the chat's outline card: what is placed in sections and what is not, and how many sections have an owner
 *  ("164 requirements placed in sections · 12 for the whole response · 5 packaging and sending · 3 left out · 11/17 sections owned"). */
export function cardCounts(o: { counts: OutlineOut['counts']; parts: { items: number; owner: string }[] }): string {
  const inSections = o.parts.reduce((n, p) => n + p.items, 0);
  const c = o.counts;
  const out = [`${inSections} ${inSections === 1 ? 'requirement' : 'requirements'} placed in sections`];
  if (c.whole) out.push(`${c.whole} for the whole response`);
  if (c.sending) out.push(`${c.sending} packaging and sending`);
  if (c.left_out) out.push(`${c.left_out} left out`);
  if (c.not_placed) out.push(`${c.not_placed} not placed`);
  out.push(`${o.parts.filter((p) => p.owner).length}/${o.parts.length} sections owned`);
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
