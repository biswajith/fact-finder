// What the fact form holds, and the patch of only what it changed.
import type { Fact } from '../api/types';

export interface FactFormValues { category: string; text: string; flags: string[]; note: string; reason: string; citationIds: string }

/** A patch of only what the form changed; the reason goes with it only when something changed. */
export function patchOf(f: Pick<Fact, 'text' | 'category' | 'note' | 'flags'>, v: FactFormValues) {
  const patch: { text?: string; category?: string; note?: string; flags?: string[]; reason?: string } = {};
  if (v.text !== f.text) patch.text = v.text;
  if (v.category !== f.category) patch.category = v.category;
  if (v.note !== f.note) patch.note = v.note;
  if ([...v.flags].sort().join() !== [...f.flags].sort().join()) patch.flags = v.flags;
  if (Object.keys(patch).length && v.reason.trim()) patch.reason = v.reason.trim();
  return patch;
}
