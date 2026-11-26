// What a fact's own page reads from the fields the list leaves out. The server sends these on a stored fact without naming them
// in the schema, so each one is read defensively here.
import type { Fact } from '../api/types';

export interface RelationEnd { factId: string; docId: string }
export interface Relation { id: string; kind: string; from: RelationEnd; to: RelationEnd }

const text = (v: unknown): string => (typeof v === 'string' ? v : '');
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

const end = (v: unknown): RelationEnd => ({ factId: text(obj(v).fact_id), docId: text(obj(v).doc_id) });

/** The links to other statements that stand (a rejected link is left out). */
export function relationsOf(f: Fact): Relation[] {
  return list(f.relations).map(obj).filter((r) => r.rejected !== true && text(r.id)).map((r) => ({ id: text(r.id), kind: text(r.kind), from: end(r.from), to: end(r.to) }));
}

/** The statement at the other end of a link. */
export const otherEnd = (r: Relation, factId: string): RelationEnd => (r.from.factId === factId ? r.to : r.from);

export const kindWords = (kind: string): string => kind.toLowerCase().replace(/_/g, ' ');

/** The readings of the category, "B, B, B", and how many agreed ("3/3"). */
export const votesOf = (f: Fact): string[] => list(f.votes).filter((v): v is string => typeof v === 'string');
export const agreementOf = (f: Fact): string => text(f.agreement);
export const playbookOf = (f: Fact): string => text(f.playbook);
export const conflictIdsOf = (f: Fact): string[] => list(f.conflicts).filter((v): v is string => typeof v === 'string');
export const problemsOf = (f: Fact): string[] => list(f.problems).filter((v): v is string => typeof v === 'string');
export const replacedByOf = (f: Fact): string => text(f.replaced_by);
export const staleOf = (f: Fact): string => text(f.stale);

/** What the fact said before it was edited, when it was. */
export function originalOf(f: Fact): { text?: string; category?: string } | null {
  const o = obj(f.original);
  return Object.keys(o).length ? { text: typeof o.text === 'string' ? o.text : undefined, category: typeof o.category === 'string' ? o.category : undefined } : null;
}

/** The words the customer gave when they chose an answer that settled this fact. */
export function resolutionOf(f: Fact): string {
  return text(obj(f.resolution).text);
}
