// What the intake pages show, worked out from the bid the server sent and the files still on their way up. Pure functions;
// the pages draw what these return.
import type { Bid, BidDocument, Playbook } from '../api/types';

export type StepKey = 'details' | 'documents' | 'speakers' | 'review' | 'run';
export const STEP_ORDER: StepKey[] = ['details', 'documents', 'speakers', 'review', 'run'];
export const STEP_TITLE: Record<StepKey, string> = {
  details: 'Bid details', documents: 'Documents', speakers: 'Call speakers', review: 'Review and start', run: 'Extraction',
};

// ---- files ----

export type Format = 'pdf' | 'word' | 'sheet' | 'json' | 'text';
export const ACCEPTED = ['.pdf', '.docx', '.xlsx', '.csv', '.json', '.txt', '.md'];
export const isAccepted = (name: string): boolean => ACCEPTED.some((e) => name.toLowerCase().endsWith(e));

const FORMATS: [string, Format][] = [['.pdf', 'pdf'], ['.docx', 'word'], ['.xlsx', 'sheet'], ['.csv', 'sheet'], ['.json', 'json']];
export function formatOf(name: string): Format {
  const n = name.toLowerCase();
  return FORMATS.find(([ext]) => n.endsWith(ext))?.[1] ?? 'text';
}
export const FORMAT_LABEL: Record<Format, string> = { pdf: 'PDF', word: 'Word', sheet: 'Spreadsheet', json: 'JSON', text: 'Text' };

/** A file on its way up (or refused), shown as a row until the server's document replaces it. */
export interface Upload { key: string; name: string; state: 'working' | 'failed'; error: string }

// ---- document types ----

export const TYPE_LABEL: Record<string, string> = {
  rfp: 'RFP', 'reissued-rfp': 'Reissued RFP', 'change-addendum': 'Change addendum', 'qa-addendum': 'Q&A addendum',
  'fill-in-template': 'Fill-in template', 'call-transcript': 'Call transcript', 'deal-notes': 'Deal notes',
};
export const typeLabel = (playbook: string): string => TYPE_LABEL[playbook] ?? playbook;

const LEVEL_WORDS: Record<string, string> = { '1': 'Buyer, binding', '4': 'Our view', 'by speaker': 'By speaker' };
export const levelWords = (pb: Playbook | undefined): string => (pb ? LEVEL_WORDS[pb.level] ?? pb.level : '');
export const isInternal = (pb: Playbook | undefined): boolean => pb?.visibility === 'internal';

export const playbookOf = (bid: Bid, name: string): Playbook | undefined => bid.playbooks.find((p) => p.name === name);
export const isCall = (bid: Bid, d: BidDocument): boolean => playbookOf(bid, d.playbook)?.spoken === true;

// ---- what a document still needs ----

const GAP_WORDS: Record<string, string> = {
  'issue date missing': 'Issue date', 'issue number missing': 'Issue number', 'previous version not chosen': 'Which document it replaces',
};

/** What a person must still fill in before the document can be confirmed. Speakers are the next step's business. */
export const gapsOf = (d: BidDocument): string[] => d.missing.flatMap((m) => (GAP_WORDS[m] ? [GAP_WORDS[m]] : []));

export type Phase = 'review' | 'confirmed' | 'read';
/** Where a document is: to check, confirmed for the next reading, or already read. */
export function phaseOf(d: BidDocument): Phase {
  if (d.result) return 'read';
  return d.confirmed ? 'confirmed' : 'review';
}

export type Filter = 'all' | 'review' | 'confirmed' | 'problems';
const hasProblem = (d: BidDocument): boolean => phaseOf(d) === 'review' && gapsOf(d).length > 0;

export interface Counts { all: number; review: number; confirmed: number; problems: number }
export function countsOf(docs: BidDocument[], uploads: Upload[]): Counts {
  return {
    all: docs.length + uploads.length,
    review: docs.filter((d) => phaseOf(d) === 'review').length,
    confirmed: docs.filter((d) => phaseOf(d) !== 'review').length,
    problems: docs.filter(hasProblem).length + uploads.filter((u) => u.state === 'failed').length,
  };
}

export function filterDocs(docs: BidDocument[], filter: Filter): BidDocument[] {
  switch (filter) {
    case 'review': return docs.filter((d) => phaseOf(d) === 'review');
    case 'confirmed': return docs.filter((d) => phaseOf(d) !== 'review');
    case 'problems': return docs.filter(hasProblem);
    default: return docs;
  }
}

/** Uploads shown in the table under a filter: the ones still working appear in All and To review, a failed one also in Problems. */
export function filterUploads(uploads: Upload[], filter: Filter): Upload[] {
  if (filter === 'all') return uploads;
  if (filter === 'problems') return uploads.filter((u) => u.state === 'failed');
  return filter === 'review' ? uploads.filter((u) => u.state === 'working') : [];
}

/** The documents ready to confirm in one go: checked, nothing missing. */
export const readyToConfirm = (docs: BidDocument[]): BidDocument[] => docs.filter((d) => phaseOf(d) === 'review' && gapsOf(d).length === 0);

/** "Accept N suggestions" shows only when the model made the suggestions (DECISIONS 14.3). */
export const suggestedByModel = (d: BidDocument): boolean => d.proposed.by === 'model';

export const confirmedDocs = (bid: Bid): BidDocument[] => bid.documents.filter((d) => d.confirmed);

/** The confirmed documents in the order the server reads them (issue order); one the order does not name comes last. */
export function inIssueOrder(bid: Bid): BidDocument[] {
  const at = new Map(bid.order.map((id, i) => [id, i]));
  return confirmedDocs(bid).sort((a, b) => (at.get(a.doc_id) ?? at.size) - (at.get(b.doc_id) ?? at.size));
}

// ---- which buyer document wins ----

/** The confirmed buyer documents (level 1) in issue order: the ones that could disagree with each other. */
export const buyerDocs = (bid: Bid): BidDocument[] => inIssueOrder(bid).filter((d) => playbookOf(bid, d.playbook)?.level === '1');

/** Whether "Which document wins" is offered: two or more buyer documents. */
export const showPrecedence = (bid: Bid): boolean => buyerDocs(bid).length >= 2;

/** The buyer documents, highest precedence first: the order the user set, then the rest latest issue first (what wins without one). */
export function precedenceStart(bid: Bid): string[] {
  const ids = buyerDocs(bid).map((d) => d.doc_id);
  const set = (bid.precedence ?? []).filter((id) => ids.includes(id));
  return [...set, ...[...ids].reverse().filter((id) => !set.includes(id))];
}

/** `order` with the item at `i` moved up (-1) or down (1); unchanged at either end. */
export function moved(order: string[], i: number, by: -1 | 1): string[] {
  const to = i + by;
  if (to < 0 || to >= order.length) return order;
  const next = [...order];
  [next[i], next[to]] = [next[to], next[i]];
  return next;
}

// ---- the steps ----

export interface StepInfo { key: StepKey; title: string; sub: string; state: 'done' | 'current' | 'todo' | 'skipped'; enabled: boolean }

export interface WizardInput {
  step: StepKey;
  bid: Bid;
  /** The details as typed in the form. */
  name: string;
  customer: string;
  uploads: Upload[];
  started: boolean;
  finished: boolean;
}

/** A call whose speakers are placed but not yet confirmed. */
const callsOpen = (bid: Bid): BidDocument[] => confirmedDocs(bid).filter((d) => isCall(bid, d) && !d.speakers_confirmed);

export const detailsOk = (i: Pick<WizardInput, 'name' | 'customer'>): boolean => i.name.trim() !== '' && i.customer.trim() !== '';
const working = (i: WizardInput): number => i.uploads.filter((u) => u.state === 'working').length;

export function documentsOk(i: WizardInput): boolean {
  const confirmed = confirmedDocs(i.bid);
  return confirmed.length > 0 && working(i) === 0 && confirmed.every((d) => gapsOf(d).length === 0);
}

const speakersOk = (i: WizardInput): boolean => callsOpen(i.bid).length === 0;
const callCount = (bid: Bid): number => confirmedDocs(bid).filter((d) => isCall(bid, d)).length;

function subOf(i: WizardInput): Record<StepKey, string> {
  const confirmed = confirmedDocs(i.bid).length;
  const calls = callCount(i.bid);
  const open = callsOpen(i.bid).length;
  return {
    details: detailsOk(i) ? [i.customer, i.bid.due && `due ${i.bid.due}`].filter(Boolean).join(' · ') : 'Name, customer, team',
    documents: i.bid.documents.length ? `${confirmed} of ${i.bid.documents.length} confirmed` : 'Upload and check each one',
    speakers: calls === 0 ? 'No calls in this bid' : `${calls - open} of ${calls} calls confirmed`,
    review: i.started ? 'Started' : 'Order, cost, start',
    run: i.finished ? 'Finished' : i.started ? 'Running' : 'Not started',
  };
}

function stateOf(i: WizardInput, key: StepKey, index: number, done: Record<StepKey, boolean>): StepInfo['state'] {
  const at = STEP_ORDER.indexOf(i.step);
  if (key === i.step) return 'current';
  if (key === 'speakers' && callCount(i.bid) === 0 && index < at) return 'skipped';
  return index < at || done[key] ? 'done' : 'todo';
}

function enabledOf(i: WizardInput, key: StepKey, index: number, done: Record<StepKey, boolean>): boolean {
  const at = STEP_ORDER.indexOf(i.step);
  if (i.started) return key === 'run' || index < at;
  const before = STEP_ORDER.slice(0, index);
  return index <= at || before.every((k) => done[k] || (k === 'speakers' && callCount(i.bid) === 0));
}

/** The rail: each step with its line, whether it is done, and whether it may be opened. */
export function railOf(i: WizardInput): StepInfo[] {
  const done: Record<StepKey, boolean> = {
    details: detailsOk(i), documents: documentsOk(i), speakers: callCount(i.bid) > 0 && speakersOk(i), review: i.started, run: i.finished,
  };
  const sub = subOf(i);
  return STEP_ORDER.map((key, index) => ({
    key, title: STEP_TITLE[key], sub: sub[key], state: stateOf(i, key, index, done), enabled: enabledOf(i, key, index, done),
  }));
}

/** Why the next step is not open yet, in words; empty when it is. */
export function blockerOf(i: WizardInput): string {
  if (i.step === 'details') return detailsOk(i) ? '' : 'Add a bid name and a customer to continue.';
  if (i.step === 'speakers') {
    const open = callsOpen(i.bid).length;
    return open === 0 ? '' : `Confirm the speakers of ${open === 1 ? 'the call' : `${open} calls`}.`;
  }
  return i.step === 'documents' ? documentsBlocker(i) : '';
}

function documentsBlocker(i: WizardInput): string {
  const busy = working(i);
  if (busy) return `Reading ${busy} ${busy === 1 ? 'document' : 'documents'}...`;
  const confirmed = confirmedDocs(i.bid);
  if (!confirmed.length) return i.bid.documents.length ? 'Confirm at least one document to continue.' : 'Add the RFP and anything that came with it.';
  return documentsOk(i) ? '' : 'A confirmed document is missing its issue date or number.';
}

/** A note under the footer when a step may go on but leaves something out. */
export function leftOutNote(i: WizardInput): string {
  if (i.step !== 'documents' || blockerOf(i)) return '';
  const left = i.bid.documents.length - confirmedDocs(i.bid).length;
  return left > 0 ? `${left} unconfirmed ${left === 1 ? 'document is' : 'documents are'} left out of this run.` : '';
}

/** Whether the Next button opens the following step. */
export function canGoNext(i: WizardInput): boolean {
  if (i.step === 'details') return detailsOk(i);
  if (i.step === 'documents') return documentsOk(i);
  return i.step === 'speakers' && speakersOk(i);
}

/** The step after `from`, skipping the speakers when the bid has no calls. */
export function nextStep(bid: Bid, from: StepKey): StepKey {
  const to = STEP_ORDER[STEP_ORDER.indexOf(from) + 1] ?? from;
  return to === 'speakers' && callCount(bid) === 0 ? 'review' : to;
}

export function previousStep(bid: Bid, from: StepKey): StepKey {
  const to = STEP_ORDER[Math.max(0, STEP_ORDER.indexOf(from) - 1)];
  return to === 'speakers' && callCount(bid) === 0 ? 'documents' : to;
}

export function nextLabel(bid: Bid, step: StepKey): string {
  if (step === 'documents') return callCount(bid) === 0 ? 'Next: review' : 'Next: speakers';
  return step === 'speakers' ? 'Next: review' : 'Next: documents';
}

/** Which step a bid opens on: the run when a job is known, details when there is no customer yet, else the documents. */
export function firstStep(bid: Bid, jobId: string | null): StepKey {
  if (jobId) return 'run';
  return bid.customer === '' && bid.documents.length === 0 ? 'details' : 'documents';
}

// ---- the estimate ----

export const ACCURACY: Record<number, string> = { 1: 'Draft: one reading', 3: 'Standard: three readings vote', 5: 'High: five readings vote' };
export const ACCURACY_SHORT = (votes: number): string => (ACCURACY[votes] ?? `${votes} readings`).split(':')[0];

export function tokens(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(2)}M`;
  return n >= 1000 ? `${Math.round(n / 1000)}k` : String(n);
}

export const dollars = (v: number | null | undefined): string => `$${(v ?? 0).toFixed(2)}`;
