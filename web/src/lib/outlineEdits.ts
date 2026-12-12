// The planning fields typed while the outline is being made. The outline is not stored until the run ends, so the route that saves them
// cannot take them yet: they are kept here, by section key, drawn on the page as they will be, and sent when the outline is stored.
import type { OutlinePlanningInput } from '../api/types';
import type { LivePart, LiveState } from './outlineLive';
import { bulkBody, type Field } from './outlinePlan';

/** What was typed: field values by section key (a place key `whole` or `sending` takes an owner only). */
export type Edits = Partial<Record<string, Partial<Record<Field, string>>>>;

export const hasEdits = (e: Edits): boolean => Object.keys(e).length > 0;

/** The edits with `set` put on each of `keys`; a field set again takes the new value. */
export function addEdits(e: Edits, keys: string[], set: Partial<Record<Field, string>>): Edits {
  const out: Edits = { ...e };
  for (const k of keys) out[k] = { ...out[k], ...set };
  return out;
}

function editedPart(p: LivePart, e: Partial<Record<Field, string>> | undefined): LivePart {
  if (!e) return p;
  const part = { ...p, ...e } as LivePart; // `status` is only ever a status of the list: the field is chosen from it
  return { ...part, owner_is_reviewer: part.owner !== '' && part.owner === part.reviewer };
}

/** The page with the typed values on its sections (and on the owners of the whole response and of packaging and sending). */
export function withEdits(o: LiveState, e: Edits): LiveState {
  if (!hasEdits(e)) return o;
  return { ...o, parts: o.parts.map((p) => editedPart(p, e[p.key])), owners: { whole: e.whole?.owner ?? o.owners.whole, sending: e.sending?.owner ?? o.owners.sending } };
}

/** The calls that save the edits on the stored outline: one per field and value over the sections it has; an edit on a section the
 *  stored outline does not have is left out. */
export function flushBodies(e: Edits, keys: string[]): OutlinePlanningInput[] {
  const have = new Set([...keys, 'whole', 'sending']);
  const groups = new Map<string, { field: Field; value: string; keys: string[] }>();
  for (const [key, set] of Object.entries(e)) {
    if (!have.has(key)) continue;
    for (const [field, value] of Object.entries(set ?? {}) as [Field, string][]) {
      const id = `${field}\n${value}`;
      groups.set(id, { field, value, keys: [...(groups.get(id)?.keys ?? []), key] });
    }
  }
  return Array.from(groups.values(), (g) => bulkBody(g.field, g.keys, g.value));
}
