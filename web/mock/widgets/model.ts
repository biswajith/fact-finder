/** Overview widgets (docs/archive/overview-widgets-proposal.md), as the mock plays them. A definition says what a widget is; an
 *  instance is what the model wrote for one bid. Nothing here calls a model: the content is written out below, and a widget
 *  described by the reader is filled from the facts its scope selects. */
import { allFacts, factById, sections, type Fact, type SummaryRow } from '../durham';

export type Shape = 'tiles' | 'rows' | 'dates' | 'list' | 'table' | 'writeup' | 'chart';
export type Origin = 'builtin' | 'library' | 'bid';
export type Refresh = 'on_read' | 'on_open' | 'by_hand';
export type Width = 'half' | 'full';

/** Which facts a widget is written from. Saved with the definition so it can run on any bid, but never shown to the
 *  reader as such: the reader sees the facts it selects and corrects them in words (`refine`). */
export interface Scope { codes: string[]; words: string[]; flags: string[]; without?: string[]; skipLevels?: number[] }

export interface WidgetDef {
  id: string; title: string; about: string; scope: Scope; shape: Shape; rows?: string[]; refresh: Refresh; origin: Origin;
  version: number;
  /** Where it came from, as the reader would say it: "Built in", "Saved from the chat on Durham". */
  made: string;
}

export interface Row { row: string; text: string; ids: string[]; unverified?: string }
export interface Item { text: string; ids: string[]; tag?: 'tentative' | 'internal' | 'unclear' | 'call' }
export interface TableRow { cells: string[]; ids: string[]; tentative?: boolean }
export interface Bar { label: string; value: number; ids: string[]; tentative?: boolean }
export interface WSection { heading: string; claims: { text: string; ids: string[] }[] }

export type Body =
  | { shape: 'tiles' }
  | { shape: 'rows'; rows: Row[] }
  | { shape: 'dates'; rows: SummaryRow[] }
  | { shape: 'list'; items: Item[] }
  | { shape: 'table'; columns: string[]; rows: TableRow[]; note?: string }
  | { shape: 'writeup'; sections: WSection[]; note?: string }
  | { shape: 'chart'; unit: string; bars: Bar[]; notDrawn: { label: string; why: string }[] };

/** What the figure check did: every claim is held against the facts it cites. */
export interface Checks { facts: number; claims: number; confirmed: number; left: { what: string; why: string }[] }

export interface Written { body: Body; checks: Checks }

export const SHAPES: { key: Shape; label: string; hint: string }[] = [
  { key: 'list', label: 'List', hint: 'One line per point, each citing its facts' },
  { key: 'table', label: 'Table', hint: 'Columns the model fills, one row per item' },
  { key: 'rows', label: 'Named rows', hint: 'The same rows on every bid, like the built-in cards' },
  { key: 'dates', label: 'Timeline', hint: 'One row per dated event, date and time checked' },
  { key: 'writeup', label: 'Write-up', hint: 'Short sections of claims, as the chat writes them' },
  { key: 'chart', label: 'Chart', hint: 'Bars, each value citing facts that hold its figure' },
];
export const shapeLabel = (s: Shape) => (s === 'tiles' ? 'Counts' : SHAPES.find((x) => x.key === s)?.label ?? s);

export const REFRESH: { key: Refresh; label: string }[] = [
  { key: 'on_read', label: 'When the bid is read' },
  { key: 'on_open', label: 'When first shown, then when out of date' },
  { key: 'by_hand', label: 'Only when I ask' },
];

export const CATEGORIES: { code: string; label: string }[] = [
  { code: 'B', label: 'Buyer' }, { code: 'PRIORITY', label: 'Buyer priorities' }, { code: 'S', label: 'Submission' },
  { code: 'D', label: 'Dates' }, { code: 'G', label: 'Gates' }, { code: 'X', label: 'Exclusions' }, { code: 'E', label: 'Evaluation' },
  { code: 'R', label: 'Requirements' }, { code: 'C', label: 'Contract' }, { code: 'Q', label: 'Questions' },
  { code: 'ACTION', label: 'Our actions' }, { code: 'COMPETITOR', label: 'Competitors' }, { code: 'BUDGET', label: 'Budget' },
  { code: 'DECIDER', label: 'Decision makers' },
];

// --- facts a scope selects: real filtering over Durham's 481 facts ----------------------------------------------

const live = (f: Fact) => !f.deleted && !(f.flags ?? []).includes('replaced');

export function select(scope: Scope): Fact[] {
  const words = scope.words.map((w) => w.toLowerCase()).filter(Boolean);
  return allFacts.filter((f) => live(f)
    && (scope.codes.length === 0 || scope.codes.includes(f.category) || (typeof f.also === 'string' && scope.codes.includes(f.also)))
    && (words.length === 0 || words.some((w) => f.text.toLowerCase().includes(w)))
    && scope.flags.every((fl) => (f.flags ?? []).includes(fl))
    && !(scope.without ?? []).some((w) => f.text.toLowerCase().includes(w.toLowerCase()))
    && !(scope.skipLevels ?? []).includes(f.level ?? 1));
}

export const pagesOf = (ids: string[]) => {
  const ps = [...new Set(ids.flatMap((id) => (factById.get(id)?.citations ?? []).slice(0, 1).map((c) => c.page ?? 0)).filter((p) => p > 0))];
  return ps.sort((a, b) => a - b).join(', ');
};

export const scopeText = (s: Scope) => {
  const cats = s.codes.map((c) => CATEGORIES.find((x) => x.code === c)?.label ?? c);
  const parts = [cats.length ? cats.join(', ') : 'Every category'];
  if (s.words.length) parts.push(`mentioning ${s.words.map((w) => `“${w}”`).join(' or ')}`);
  if (s.flags.length) parts.push(`flagged ${s.flags.join(', ')}`);
  return parts.join(', ');
};

const SOURCE: Record<number, string> = { 1: 'the RFP and addenda', 2: 'the call', 3: 'the team', 4: 'our notes' };

/** Where the facts come from, as the reader thinks of it: "12 from the RFP and addenda, 3 from the call". */
export function sourcesOf(facts: Fact[]): string {
  const n = new Map<number, number>();
  for (const f of facts) n.set(f.level ?? 1, (n.get(f.level ?? 1) ?? 0) + 1);
  return [...n.entries()].sort((a, b) => a[0] - b[0]).map(([l, c]) => `${c} from ${SOURCE[l] ?? 'other sources'}`).join(', ');
}

/** A correction in the reader's words ("also include cyber insurance", "leave out our notes") applied to a scope. The
 *  real app would ask the model, which also uses the chat's search by meaning; the mock reads a few phrasings. */
export function refine(scope: Scope, said: string): { scope: Scope; did: string } {
  const t = said.toLowerCase().trim();
  const next: Scope = structuredClone({ ...scope, without: scope.without ?? [], skipLevels: scope.skipLevels ?? [] });
  const stop = new Set(['the', 'a', 'an', 'of', 'and', 'or', 'to', 'for', 'with', 'in', 'on', 'any', 'all', 'about', 'facts', 'fact', 'anything', 'also', 'include', 'add', 'plus', 'leave', 'out', 'without', 'exclude', 'drop', 'remove', 'not', 'those', 'that', 'mention', 'mentioning', 'from']);
  const keywords = (x: string) => x.split(/[^a-z0-9$]+/).filter((w) => w.length > 2 && !stop.has(w));
  if (/leave out|without|exclude|drop|remove|\bno\b|\bnot\b/.test(t)) {
    if (/note|internal|our own/.test(t)) { next.skipLevels!.push(4); return { scope: next, did: 'Left out our own notes' }; }
    if (/call|transcript|meeting/.test(t)) { next.skipLevels!.push(2); return { scope: next, did: 'Left out what was said on the call' }; }
    const ws = keywords(t.replace(/.*?(leave out|without|exclude|drop|remove|\bno\b|\bnot\b)/, ''));
    next.without!.push(...ws);
    return { scope: next, did: ws.length ? `Left out facts about ${ws.map((w) => `“${w}”`).join(', ')}` : 'Nothing to leave out' };
  }
  const rule = RULES.find((r) => r.test.test(t));
  const ws = keywords(t);
  if (rule) for (const c of rule.codes) if (next.codes.length && !next.codes.includes(c)) next.codes.push(c);
  for (const w of ws) if (!next.words.includes(w)) next.words.push(w);
  next.without = next.without!.filter((w) => !ws.includes(w));
  return { scope: next, did: ws.length ? `Also took facts about ${ws.map((w) => `“${w}”`).join(', ')}` : 'Nothing to add' };
}

// --- the built-ins: today's eight sections and the counts ----------------------------------------------------

const sc = (codes: string[], words: string[] = [], flags: string[] = []): Scope => ({ codes, words, flags });

export const BUILTINS: WidgetDef[] = [
  { id: 'tiles', title: 'Counts', about: 'Open conflicts, risks, mandatory and unclear facts, counted by code.', scope: sc([]), shape: 'tiles', refresh: 'on_read', origin: 'builtin', version: 1, made: 'Built in' },
  ...sections.map((s): WidgetDef => ({
    id: s.key, title: s.title, scope: sc(s.codes, [], []), shape: s.key === 'dates' ? 'dates' : 'rows',
    rows: s.key === 'dates' ? undefined : s.rows.map((r) => r.row), refresh: 'on_read', origin: 'builtin', version: 1, made: 'Built in',
    about: ({
      buyer: 'Who the buyer is, what they are buying and why.', submission: 'How, when and in what form to submit.',
      gates: 'What decides whether we may bid at all.', scoring: 'How proposals are scored and who decides.',
      questions: 'Contradictions and points the documents leave unclear.', contract: 'The terms and risks of the contract.',
      requirements: 'What the work must deliver.', dates: 'Every dated event, in order.',
    } as Record<string, string>)[s.key] ?? s.title,
  })),
];

export function builtinWritten(id: string): Written | undefined {
  const s = sections.find((x) => x.key === id);
  if (!s) return id === 'tiles' ? { body: { shape: 'tiles' }, checks: { facts: 0, claims: 0, confirmed: 0, left: [] } } : undefined;
  const body: Body = s.key === 'dates'
    ? { shape: 'dates', rows: s.rows }
    : { shape: 'rows', rows: s.rows.map((r) => ({ row: r.row, text: r.text, ids: r.fact_ids, unverified: r.checked ? undefined : 'A figure is in none of its facts' })) };
  return { body, checks: { facts: s.fact_count, claims: s.rows.length, confirmed: s.rows.filter((r) => r.checked).length, left: [] } };
}

// --- the library the mock starts with -------------------------------------------------------------------------

export const SEED_LIBRARY: WidgetDef[] = [
  { id: 'lib_insurance', title: 'Insurance requirements', origin: 'library', version: 1, shape: 'table', refresh: 'on_open',
    about: 'Each insurance cover the contract asks for, its minimum limit, and what else it must include. Mark anything not final.',
    scope: sc(['C'], ['insurance', 'liability', 'insured']), made: 'Saved from the chat on Albany CCTV, 14 Nov' },
  { id: 'lib_priorities', title: 'Buyer priorities and pain points', origin: 'library', version: 1, shape: 'list', refresh: 'on_open',
    about: 'What the buyer says matters most and what hurts today, for the executive summary and win themes. Say where each came from.',
    scope: sc(['PRIORITY', 'B'], ['prefer', 'priorit', 'wants', 'manual', 'single source', 'thin']), made: 'Added from a description, 20 Nov' },
  { id: 'lib_competitors', title: 'Where we stand against competitors', origin: 'library', version: 1, shape: 'writeup', refresh: 'by_hand',
    about: 'Who we are up against, their weak points, and where to press. Internal only.',
    scope: sc(['COMPETITOR', 'PRIORITY', 'ACTION'], ['compet', 'integrator', 'brightline', 'reference', 'utility billing']), made: 'Saved from the chat on Transit Hub CCTV, 26 Nov' },
];

// --- what the "model" wrote: the content of the known widgets -----------------------------------------------

const insuranceTable: Written = {
  body: {
    shape: 'table', columns: ['Cover', 'Minimum', 'Also required'],
    rows: [
      { cells: ['Commercial General Liability', '$1,000,000 per occurrence; $2,000,000 aggregate', 'City named additional insured; may not exclude products and completed operations, contractual, cross, or personal and advertising injury liability'], ids: ['f_223538f04b', 'f_9cb6df17a7', 'f_0401545930'] },
      { cells: ['Automobile Liability', '$1,000,000 combined single limit', 'Owned, non-owned and hired automobiles; hired and non-owned only, when we own none'], ids: ['f_ad4c2dfb8f', 'f_47faf969c0', 'f_752e61cf2a'] },
      { cells: ['Umbrella or Excess Liability', 'No per-occurrence minimum; aggregate at least the highest each-occurrence limit', 'City named additional insured unless the certificate says follow-form'], ids: ['f_2e31bd4794', 'f_d6686119e6'] },
      { cells: ['Workers’ compensation and employers liability', 'NC General Statute Chapter 97; $1,000,000 each accident, each employee and policy limit', '—'], ids: ['f_ad54a502dd'] },
      { cells: ['Certificate of insurance', '—', 'Shows the cover, limits and endorsements; at least 30 days’ notice of cancellation where available'], ids: ['f_1bf671a78b'] },
      { cells: ['Cyber liability', '$5 million, not final', 'Risk Management may ask for it; it is not in section 3.8. From the call and our notes'], ids: ['f_bf03601009', 'f_471e36c36d'], tentative: true },
    ],
    note: 'All cover is at the contractor’s expense, primary, for the whole contract.',
  },
  checks: { facts: 16, claims: 15, confirmed: 14, left: [{ what: '“and non-contributory” in the note', why: '“non-contributory” is in none of the facts cited' }] },
};

const insuranceChart: Written = {
  body: {
    shape: 'chart', unit: '$', bars: [
      { label: 'General liability, aggregate', value: 2_000_000, ids: ['f_223538f04b'] },
      { label: 'General liability, per occurrence', value: 1_000_000, ids: ['f_223538f04b'] },
      { label: 'Automobile, combined single limit', value: 1_000_000, ids: ['f_ad4c2dfb8f'] },
      { label: 'Employers liability, each accident', value: 1_000_000, ids: ['f_ad54a502dd'] },
      { label: 'Cyber liability (not final)', value: 5_000_000, ids: ['f_bf03601009'], tentative: true },
    ],
    notDrawn: [{ label: 'Umbrella or Excess', why: 'No figure of its own: at least the highest each-occurrence limit' }],
  },
  checks: { facts: 16, claims: 6, confirmed: 5, left: [{ what: 'Umbrella or Excess', why: 'no figure in its fact to draw' }] },
};

const priorities: Written = {
  body: {
    shape: 'list', items: [
      { text: 'Finance and Procurement first, then HR and Payroll, then utility billing last.', ids: ['f_11c4764f44', 'f_56178940ad'], tag: 'call' },
      { text: 'Payroll live on January 1, 2026, for a clean tax year.', ids: ['f_47197b92dc', 'f_56178940ad'], tag: 'call' },
      { text: 'A phased plan that spells out City staff time, because City staff are thin.', ids: ['f_f2908fd868'], tag: 'call' },
      { text: 'Utility billing must be right; Kevin decides whether he trusts us.', ids: ['f_61df5ea363'], tag: 'internal' },
      { text: 'No single source of truth: a growing challenge as resident expectations rise.', ids: ['f_4dc3bca943'] },
      { text: 'Users across the City rely on manual work across many systems of record.', ids: ['f_c3ec948d17', 'f_1a5dda8b7c'] },
      { text: 'Existing applications and manual tools do not support the capabilities the City needs.', ids: ['f_c9bcf57636'] },
    ],
  },
  checks: { facts: 23, claims: 7, confirmed: 7, left: [] },
};

const competitors: Written = {
  body: {
    shape: 'writeup', note: 'Internal: from our notes and the call. Not for the proposal text.',
    sections: [
      { heading: 'Who we are up against', claims: [
        { text: 'Two national integrators and Brightline, a regional Oracle partner.', ids: ['f_cc707d93a4'] },
        { text: 'The national integrators have larger municipal client lists but weak utility-billing references.', ids: ['f_90cf786230'] },
      ] },
      { heading: 'Where to press', claims: [
        { text: 'Utility billing is what the buyer cares about most, and it is where the nationals are weakest: lead with our utility-billing references.', ids: ['f_61df5ea363', 'f_90cf786230'] },
        { text: 'Close the reference gap before references are called: Riverbend qualifies, Pine Hollow does not; the Lakemont teaming agreement would add a 165k municipal reference.', ids: ['f_2bdda47582', 'f_105ff4fa3c'] },
      ] },
    ],
  },
  checks: { facts: 12, claims: 5, confirmed: 4, left: [{ what: 'Brightline is pricing around $9M', why: 'our notes say not to use it' }] },
};

const actions: Written = {
  body: {
    shape: 'list', items: [
      { text: 'Decide on a second municipal reference or teaming by 8/9.', ids: ['f_7a4930ee48'] },
      { text: 'Nadia Brooks: secure the Lakemont teaming agreement and its 165k reference, or use the fallback. This blocks the mandatory reference requirement.', ids: ['f_105ff4fa3c'] },
      { text: 'Legal: check whether the RFP allows our standard 90-day price validity.', ids: ['f_eaba339954', 'f_5a095df90d'] },
      { text: 'Legal: treat termination for convenience on 30 days’ notice as an exception.', ids: ['f_b044194a3e'] },
      { text: 'Marco Delgado: get the current livable wage rate; the RFP’s is out of date.', ids: ['f_4cb664691a'], tag: 'unclear' },
      { text: 'Prepare the presentation team and hold two dry runs before 2024-09-16.', ids: ['f_a6947105fe'] },
      { text: 'Lakemont Utility Advisors is under discussion as a utility-billing teaming partner.', ids: ['f_8636357da9'], tag: 'tentative' },
    ],
  },
  checks: { facts: 14, claims: 7, confirmed: 7, left: [{ what: 'The team decided to bid on 2024-05-21', why: 'already done, not an open action' }] },
};

const evaluation: Written = {
  body: {
    shape: 'list', items: [
      { text: 'Project Understanding: insight into the City’s challenges, risks and priorities.', ids: ['f_e7bd611a9e'] },
      { text: 'Project Management: methodology, staff skills, and the implementation and training plan.', ids: ['f_af28387c9a'] },
      { text: 'Implementation Approach: discovery, data migration, interfaces, training, testing and support.', ids: ['f_fa32fca003'] },
      { text: 'Experience & Qualifications: Oracle ERP work, including two municipalities of 100k–500k.', ids: ['f_30434119e7'] },
      { text: 'Cost: indicative project, support, training and maintenance costs.', ids: ['f_05b912c9b4'] },
    ],
  },
  checks: { facts: 5, claims: 5, confirmed: 5, left: [{ what: 'Points or weights', why: 'no criterion states any, so nothing could be charted' }] },
};

const AUTHORED: Record<string, Written> = {
  lib_insurance: insuranceTable, chat_insurance: insuranceTable, chat_insurance_chart: insuranceChart,
  lib_priorities: priorities, lib_competitors: competitors, lib_actions: actions, chat_competitors: competitors, chat_evaluation: evaluation,
};

/** What the model would write for a definition. Known widgets have their content written out; any other is drawn from
 *  the facts its scope selects (the real app would have the model shorten them). */
export function write(def: WidgetDef): Written {
  if (def.origin === 'builtin') return builtinWritten(def.id)!;
  const known = AUTHORED[def.id];
  if (known) return { ...known, checks: { ...known.checks, facts: select(def.scope).length } };
  const facts = select(def.scope);
  const picked = facts.slice(0, 7);
  const tag = (f: Fact): Item['tag'] => ((f.flags ?? []).includes('tentative') ? 'tentative' : (f.flags ?? []).includes('unclear') ? 'unclear' : (f.level ?? 1) === 4 ? 'internal' : (f.level ?? 1) > 1 ? 'call' : undefined);
  const checks: Checks = { facts: facts.length, claims: picked.length, confirmed: picked.length, left: [] };
  const short = (t: string) => (t.length > 170 ? `${t.slice(0, 167).replace(/\s+\S*$/, '')}…` : t);
  switch (def.shape) {
    case 'table':
      return { body: { shape: 'table', columns: ['Point', 'Source'], rows: picked.map((f) => ({ cells: [short(f.text), (f.level ?? 1) === 1 ? 'Buyer document' : (f.level ?? 1) === 4 ? 'Our notes' : 'Call'], ids: [f.fact_id], tentative: (f.flags ?? []).includes('tentative') })) }, checks };
    case 'writeup':
      return { body: { shape: 'writeup', sections: [{ heading: def.title, claims: picked.map((f) => ({ text: short(f.text), ids: [f.fact_id] })) }] }, checks };
    case 'rows':
      return { body: { shape: 'rows', rows: (def.rows?.length ? def.rows : ['Summary']).map((r, i) => ({ row: r, text: picked[i] ? short(picked[i].text) : 'Not stated.', ids: picked[i] ? [picked[i].fact_id] : [] })) }, checks };
    case 'chart':
      return { body: { shape: 'chart', unit: '', bars: [], notDrawn: picked.slice(0, 3).map((f) => ({ label: short(f.text).slice(0, 60), why: 'no figure that can be drawn' })) },
        checks: { ...checks, confirmed: 0, left: [{ what: 'Every value', why: 'none of the facts holds a figure to draw' }] } };
    case 'dates': {
      const rows = facts.filter((f) => /\b20\d\d-\d\d-\d\d\b/.test(f.text)).slice(0, 8).map((f): SummaryRow => ({ row: f.text.match(/\b20\d\d-\d\d-\d\d\b/)![0], text: short(f.text), page: pagesOf([f.fact_id]), fact_ids: [f.fact_id], checked: true }));
      return { body: { shape: 'dates', rows: rows.sort((a, b) => a.row.localeCompare(b.row)) }, checks: { ...checks, claims: rows.length, confirmed: rows.length } };
    }
    default:
      return { body: { shape: 'list', items: picked.map((f) => ({ text: short(f.text), ids: [f.fact_id], tag: tag(f) })) }, checks };
  }
}

// --- DEFINE: a description to a proposed definition -------------------------------------------------------

const RULES: { test: RegExp; title: string; codes: string[]; words?: string[]; flags?: string[]; shape?: Shape }[] = [
  { test: /insur|indemn|bond/, title: 'Insurance requirements', codes: ['C'], words: ['insurance', 'liability', 'insured'], shape: 'table' },
  { test: /compet|rival|brightline|integrator/, title: 'Competitors', codes: ['COMPETITOR'], shape: 'writeup' },
  { test: /action|to-?do|owner|follow.?up|task/, title: 'Open actions', codes: ['ACTION'] },
  { test: /priorit|pain|goal|win theme|care about/, title: 'Buyer priorities', codes: ['PRIORITY', 'B'], words: ['prefer', 'priorit', 'wants', 'challenge'] },
  { test: /deadline|date|when|schedule|timeline|milestone/, title: 'Dates', codes: ['D'], shape: 'dates' },
  { test: /scor|evaluat|criteri|weight/, title: 'Evaluation criteria', codes: ['E', 'DECIDER'] },
  { test: /price|pricing|cost|budget|payment/, title: 'Pricing and payment', codes: ['C', 'BUDGET', 'S'], words: ['price', 'pricing', 'cost', 'payment', 'invoice'] },
  { test: /train/, title: 'Training', codes: ['R'], words: ['train'] },
  { test: /data migrat|migrat/, title: 'Data migration', codes: ['R'], words: ['migrat'] },
  { test: /staff|personnel|team|resume/, title: 'Staffing', codes: ['R', 'E'], words: ['staff', 'personnel', 'team'] },
  { test: /terminat|exception|legal/, title: 'Terms to take to Legal', codes: ['C', 'ACTION'], words: ['terminat', 'validity', 'exception', 'indemn'], flags: [] },
  { test: /risk/, title: 'Risks', codes: [], flags: ['risk'] },
  { test: /mandatory|must/, title: 'Mandatory requirements', codes: ['R'], flags: ['mandatory'] },
];

export function define(description: string): Omit<WidgetDef, 'id' | 'origin' | 'version' | 'made'> {
  const d = description.toLowerCase();
  const rule = RULES.find((r) => r.test.test(d));
  const shape: Shape = /\bchart|graph|bar/.test(d) ? 'chart' : /\btable|column|each .* with/.test(d) ? 'table'
    : /summar|explain|brief|write.?up/.test(d) ? 'writeup' : rule?.shape ?? 'list';
  const stop = new Set(['the', 'a', 'an', 'of', 'and', 'or', 'to', 'for', 'with', 'in', 'on', 'what', 'which', 'every', 'each', 'all', 'show', 'me', 'list', 'table', 'summary', 'give', 'their', 'our', 'we', 'is', 'are', 'that', 'this', 'bid']);
  const words = rule ? rule.words ?? [] : d.split(/[^a-z0-9]+/).filter((w) => w.length > 3 && !stop.has(w)).slice(0, 3);
  const title = rule?.title ?? (description.trim().replace(/[.?!]+$/, '').split(/\s+/).slice(0, 6).join(' ').replace(/^./, (c) => c.toUpperCase()) || 'New widget');
  return { title, about: description.trim(), scope: { codes: rule?.codes ?? [], words, flags: rule?.flags ?? [] }, shape, refresh: 'on_open' };
}

// --- profiles -----------------------------------------------------------------------------------------

export interface Card { id: string; width: Width }
export interface Layout { cards: Card[]; hidden: string[] }

const card = (id: string, width: Width = 'half'): Card => ({ id, width });

export const PROFILES: { key: string; label: string; about: string; layout: Layout }[] = [
  { key: 'manager', label: 'Bid manager', about: 'Deadlines, gates and compliance first',
    layout: { cards: [card('tiles', 'full'), card('dates', 'full'), card('submission'), card('gates'), card('buyer'), card('scoring'), card('contract'), card('requirements'), card('questions')], hidden: [] } },
  { key: 'writer', label: 'Bid writer', about: 'The buyer, what is scored, and the win themes first',
    layout: { cards: [card('buyer'), card('lib_priorities'), card('scoring'), card('lib_competitors'), card('requirements', 'full'), card('dates', 'full'), card('questions')], hidden: ['tiles', 'submission', 'gates', 'contract'] } },
];
