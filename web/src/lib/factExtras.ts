// What a fact's own page reads from the fields the list leaves out. The server sends these on a stored fact without naming them
// in the schema, so each one is read defensively here.
import type { Citation, Fact } from '../api/types';
import { isReplaced } from './factsView';

export interface RelationEnd { factId: string; docId: string; unit: string }
export interface Relation { id: string; kind: string; from: RelationEnd; to: RelationEnd }

const text = (v: unknown): string => (typeof v === 'string' ? v : '');
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);
const obj = (v: unknown): Record<string, unknown> => (v && typeof v === 'object' && !Array.isArray(v) ? (v as Record<string, unknown>) : {});

const end = (v: unknown): RelationEnd => ({ factId: text(obj(v).fact_id), docId: text(obj(v).doc_id), unit: text(obj(v).unit) });

/** The links to other statements that stand (a rejected link is left out). */
export function relationsOf(f: Fact): Relation[] {
  return list(f.relations).map(obj).filter((r) => r.rejected !== true && text(r.id)).map((r) => ({ id: text(r.id), kind: text(r.kind), from: end(r.from), to: end(r.to) }));
}

const FROM_WORDS: Record<string, string> = {
  REPLACES: 'Replaces', REMOVES: 'Removes', ADDS: 'Adds to', CLARIFIES: 'Clarifies', CONFIRMS: 'Confirms', DISAGREES: 'Disagrees with',
};
const TO_WORDS: Record<string, string> = {
  REPLACES: 'Replaced by', REMOVES: 'Removed by', ADDS: 'Added to by', CLARIFIES: 'Clarified by', CONFIRMS: 'Confirmed by', DISAGREES: 'Disagrees with',
};

export interface RelationLine {
  id: string;
  /** The link from this fact's point of view: "Replaces", "Confirmed by". */
  words: string;
  /** The fact at the other end; its `factId` is "" when the link points at a passage no fact stands on. */
  other: RelationEnd;
}

/** Each live link of a fact, worded from its point of view. A link shared by two targets shows once for each other end. */
export function relationLines(f: Fact): RelationLine[] {
  const seen = new Set<string>();
  const out: RelationLine[] = [];
  for (const r of relationsOf(f)) {
    const fromHere = r.from.factId === f.fact_id;
    const other = fromHere ? r.to : r.from;
    const key = `${r.id}|${other.factId}|${other.docId}|${other.unit}`;
    if (seen.has(key)) continue;
    seen.add(key);
    out.push({ id: r.id, words: (fromHere ? FROM_WORDS : TO_WORDS)[r.kind] ?? r.kind.toLowerCase(), other });
  }
  return out;
}

export type ReplacedState = { kind: 'by'; id: string } | { kind: 'removed' } | { kind: 'plain' } | null;

/** How to say a fact is no longer current: replaced by a fact, removed by a later document, or just replaced; null when it is current. */
export function replacedState(f: Fact): ReplacedState {
  if (!isReplaced(f)) return null;
  const by = replacedByOf(f);
  if (by) return { kind: 'by', id: by };
  return relationsOf(f).some((r) => r.kind === 'REMOVES' && r.to.factId === f.fact_id) ? { kind: 'removed' } : { kind: 'plain' };
}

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

const LEVELS: Record<number, string> = {
  1: 'Level 1: a buyer document (the RFP or an addendum). It decides.',
  2: 'Level 2: what the buyer said on a call.',
  3: 'Level 3: a team member speaking.',
  4: 'Level 4: our own notes. Never beats the buyer.',
};

/** What a level means, for the chip's tooltip; empty when the fact has no level. */
export const levelTitle = (level: number | null | undefined): string => (level ? LEVELS[level] ?? '' : '');

/** Whether a fact is internal only: it has citations and every one is from an internal document. */
export const internalOnly = (citations: Pick<Citation, 'visibility'>[]): boolean => citations.length > 0 && citations.every((c) => c.visibility === 'internal');
