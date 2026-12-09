// The sub-sections of a part as the outline page shows them (DECISIONS 51): numbered under the part, in groups, counted without criteria,
// with nothing lost: an item the plan puts in no sub-section is in "Not in a sub-section". The part's plan decides; nothing is stored here.
import type { OutlineItem, OutlinePlan } from '../api/types';

/** The part as far as sub-sections need it: its items, the items it only mentions, and its plan (null until the plan has arrived). */
export interface SubPart { key: string; items: OutlineItem[]; also: OutlineItem[]; plan: OutlinePlan | null }

/** One entry of a group: an item the part answers, or one it only mentions (`also`; it is answered at `item.main`). */
export interface SubEntry { item: OutlineItem; also: boolean }

/** A sub-section: numbered under the part ("9.1"), with the items it holds. Criteria are never in one, so `n` counts none. */
export interface Sub { i: number; id: string; no: string; title: string; proposed: boolean; entries: SubEntry[]; n: number }

/** The shape of a split part: items for the whole part, one block per sub-section, and the part's own items that are in neither. */
export interface Split { reason: string; subs: Sub[]; whole: SubEntry[]; rest: OutlineItem[]; placed: Set<string> }

/** The element ids the left list and the links scroll to. */
export const subId = (partKey: string, i: number): string => `sub-${partKey}-${i}`;
export const wholeId = (partKey: string): string => `whole-${partKey}`;
export const restId = (partKey: string): string => `rest-${partKey}`;

/** A sub-section's title as shown: the buyer's own number ("7.1.") is dropped, because the sub-sections are numbered by part. */
export const subTitle = (t: string): string => t.trim().replace(/^\d+(\.\d+)*\.?\s+/, '');

/** The split of a part, or null when it has no sub-sections or no plan yet. `no` is the part's number, which leads each sub-section's. */
export function splitOf(p: SubPart, no: number | string): Split | null {
  const sp = p.plan?.split;
  if (!sp || !sp.subsections.length) return null;
  const by = new Map<string, SubEntry>();
  for (const item of p.items) by.set(item.label, { item, also: false });
  for (const item of p.also) if (!by.has(item.label)) by.set(item.label, { item, also: true });
  const pick = (labels: string[]) => Array.from(new Set(labels)).map((l) => by.get(l)).filter((e): e is SubEntry => !!e && e.item.list !== 'criterion');
  const prefix = String(no || p.key);
  const subs = sp.subsections.map((x, i): Sub => {
    const entries = pick(x.labels);
    return { i, id: subId(p.key, i), no: `${prefix}.${i + 1}`, title: subTitle(x.title), proposed: x.proposed, entries, n: entries.length };
  });
  const whole = pick(sp.at_part_level);
  const placed = new Set([...subs.flatMap((x) => x.entries), ...whole].map((e) => e.item.label));
  return { reason: sp.reason, subs, whole, rest: p.items.filter((i) => !placed.has(i.label) && i.list !== 'criterion'), placed };
}

/** The line under a part's header: split into n sub-sections, or not split; null when the plan says neither. */
export function splitLine(plan: OutlinePlan | null): { split: boolean; n: number; reason: string } | null {
  const sp = plan?.split;
  if (!sp) return null;
  const n = sp.subsections.length;
  return n === 0 && !sp.reason ? null : { split: n > 0, n, reason: sp.reason };
}

/** The sub-sections whose title has `t` (lower case) in it; all of them when `t` is empty. */
export const subsMatching = (sp: Split | null, t: string): Sub[] => (sp?.subs ?? []).filter((x) => !t || x.title.toLowerCase().includes(t));

/** Where each item sits among the sub-sections of the part that answers it ("9.1 Title", or "Whole part"); items of a part that is not split are left out. */
export function subOfItems(parts: SubPart[], numbers: Record<string, number>): Map<string, string> {
  const out = new Map<string, string>();
  const mark = (es: SubEntry[], where: string) => es.filter((e) => !e.also).forEach((e) => out.set(e.item.label, where));
  for (const p of parts) {
    const sp = splitOf(p, numbers[p.key] ?? 0);
    if (!sp) continue;
    mark(sp.whole, 'Whole part');
    sp.subs.forEach((x) => mark(x.entries, `${x.no} ${x.title}`));
  }
  return out;
}

/** How many sub-sections each part has, by key; a part with none (or no plan yet) is left out. */
export function subCounts(parts: { key: string; plan: OutlinePlan | null }[]): Record<string, number> {
  const out: Record<string, number> = {};
  for (const p of parts) { const n = p.plan?.split.subsections.length ?? 0; if (n > 0) out[p.key] = n; }
  return out;
}

/** "3 sub-sections" */
export const subsWord = (n: number): string => `${n} sub-section${n === 1 ? '' : 's'}`;
