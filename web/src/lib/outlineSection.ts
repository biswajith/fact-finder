// What one section's page says that code works out: whether it is a checklist, its requirements grouped under the buyer's headings,
// and the facts it checks (no model): what no criterion scores, a page limit not given, a section the outline added, nothing asked, open conflicts.
import type { OutlineItem } from '../api/types';
import { orderedReqs, type ReqRow } from './outlinePlan';

interface SectionLike { kind: string; limit: string; proposed: boolean; items: OutlineItem[]; criteria: OutlineItem[] }

/** A form or attachment no criterion scores is a checklist of what to fill in or attach. */
export const isChecklist = (p: Pick<SectionLike, 'kind' | 'criteria'>): boolean => (p.kind === 'form' || p.kind === 'attachment') && p.criteria.length === 0;

export const NO_HEADING = 'No heading given';

/** The section's requirements grouped under the buyer's heading each came from, in the buyer's order, a pass/fail condition first. */
export function headingGroups(items: OutlineItem[]): { heading: string; reqs: ReqRow[] }[] {
  const groups: { heading: string; reqs: ReqRow[] }[] = [];
  for (const r of orderedReqs(items)) {
    const heading = r.heading || NO_HEADING;
    const at = groups.find((g) => g.heading === heading);
    if (at) at.reqs.push(r); else groups.push({ heading, reqs: [r] });
  }
  return groups;
}

export interface Checked { text: string; conflictId?: string }

/** The facts code finds about a section, one line each; a line about an open conflict carries its ID, for the link to Conflicts. */
export function checkedOf(p: SectionLike & { key: string }, conflicts: { id: string; parts: string[]; title: string; internal: boolean }[]): Checked[] {
  const out: Checked[] = [];
  if (!isChecklist(p) && p.criteria.length === 0) out.push({ text: 'No criterion scores this section on its own.' });
  if (!p.limit.trim()) out.push({ text: 'The buyer gives no page limit for it.' });
  if (p.proposed) out.push({ text: "The outline added this section: the buyer's format does not name it." });
  if (p.items.length === 0) out.push({ text: 'Nothing is asked of it directly.' });
  for (const c of conflicts.filter((x) => x.parts.includes(p.key))) out.push({ text: `An open conflict touches its requirements: ${c.internal ? 'from our own records' : c.title}`, conflictId: c.id });
  return out;
}
