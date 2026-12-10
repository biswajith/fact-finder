import { describe, expect, it } from 'vitest';
import type { Bid, BidDocument } from '../api/types';
import {
  accepts, blockerOf, buyerDocs, canGoNext, countsOf, filterDocs, filterUploads, firstStep, formatOf, gapsOf, inIssueOrder, leftOutNote, moved, nextLabel, nextStep,
  phaseOf, precedenceStart, previousStep, railOf, readyToConfirm, showPrecedence, suggestedByModel, tokens, typeLabel, levelWords, type WizardInput,
} from './intakeView';

const PLAYBOOKS = [
  { name: 'rfp', label: 'RFP', description: '', role: 'base', spoken: false, level: '1', visibility: 'external', calls: [], votes: 3 },
  { name: 'change-addendum', label: 'Change addendum', description: '', role: 'change', spoken: false, level: '1', visibility: 'external', calls: [], votes: 3 },
  { name: 'call-transcript', label: 'Call transcript', description: '', role: 'context', spoken: true, level: 'by speaker', visibility: 'internal', calls: [], votes: 3 },
];
const doc = (no: number, over: Record<string, unknown> = {}) => ({
  no, doc_id: `d${no}`, label: `D${no}`, file_name: `d${no}.pdf`, playbook: 'rfp', issue_number: null, issue_date: null, previous: null, confirmed: false,
  speakers: [], speakers_confirmed: false, status: 'uploaded', error: '', result: '', run: '', missing: [], pages: 1, proposed: { by: 'rules' }, ...over,
}) as unknown as BidDocument;
const bid = (documents: BidDocument[], over: Partial<Bid> = {}): Bid => ({
  bid_id: 'b', name: 'B', deal_id: 'b', customer: 'Albany', due: null, precedence: null, team: [], documents, order: documents.map((d) => d.doc_id), playbooks: PLAYBOOKS, run: '', ...over,
});
const input = (b: Bid, over: Partial<WizardInput> = {}): WizardInput => ({ step: 'documents', bid: b, name: b.name, customer: b.customer, uploads: [], started: false, finished: false, ...over });

describe('files', () => {
  it('accepts a file whose suffix the server reads, in any case', () => {
    expect(['a.pdf', 'b.DOCX', 'c.md', 'd.vtt'].map((n) => accepts(['.pdf', '.docx', '.md'], n))).toEqual([true, true, true, false]);
    expect(accepts([], 'a.pdf')).toBe(false);
  });

  it('knows what to call each format', () => {
    expect(['a.pdf', 'b.docx', 'c.xlsx', 'd.csv', 'e.json', 'f.md', 'g'].map(formatOf)).toEqual(['pdf', 'word', 'sheet', 'sheet', 'json', 'text', 'text']);
  });
});

describe('what a document needs', () => {
  it('names what is missing in words and leaves the speakers to their own step', () => {
    expect(gapsOf(doc(1, { missing: ['issue date missing', 'speakers not confirmed', 'issue number missing', 'type not confirmed'] }))).toEqual(['Issue date', 'Issue number']);
    expect(gapsOf(doc(1, { missing: ['previous version not chosen'] }))).toEqual(['Which document it replaces']);
  });

  it('is to check, confirmed or read', () => {
    expect([doc(1), doc(2, { confirmed: true }), doc(3, { confirmed: true, result: 'r1' })].map(phaseOf)).toEqual(['review', 'confirmed', 'read']);
  });

  it('counts and filters the table, uploads included', () => {
    const docs = [doc(1, { missing: ['issue date missing'] }), doc(2), doc(3, { confirmed: true })];
    const uploads = [{ key: 'a', name: 'a.pdf', state: 'working' as const, error: '' }, { key: 'b', name: 'b.pdf', state: 'failed' as const, error: 'x' }];
    expect(countsOf(docs, uploads)).toEqual({ all: 5, review: 2, confirmed: 1, problems: 2 });
    expect(filterDocs(docs, 'problems').map((d) => d.no)).toEqual([1]);
    expect(filterDocs(docs, 'confirmed').map((d) => d.no)).toEqual([3]);
    expect(filterUploads(uploads, 'review').map((u) => u.key)).toEqual(['a']);
    expect(filterUploads(uploads, 'problems').map((u) => u.key)).toEqual(['b']);
    expect(filterUploads(uploads, 'confirmed')).toEqual([]);
  });

  it('offers to confirm the documents that are checked and complete', () => {
    expect(readyToConfirm([doc(1), doc(2, { missing: ['issue date missing'] }), doc(3, { confirmed: true })]).map((d) => d.no)).toEqual([1]);
  });

  it('reads in the issue order the server gives', () => {
    const b = bid([doc(1, { confirmed: true }), doc(2, { confirmed: true }), doc(3)], { order: ['d2', 'd1', 'd3'] });
    expect(inIssueOrder(b).map((d) => d.no)).toEqual([2, 1]);
  });

  it('puts a confirmed document the order does not name last, and lists each once', () => {
    const b = bid([doc(1, { confirmed: true }), doc(2, { confirmed: true }), doc(3, { confirmed: true })], { order: ['d3', 'd1'] });
    expect(inIssueOrder(b).map((d) => d.no)).toEqual([3, 1, 2]);
  });

  it("shows a document type by its playbook's label, or its name when the bid has no such playbook", () => {
    const b = bid([]);
    expect(['rfp', 'call-transcript', 'other'].map((p) => typeLabel(b, p))).toEqual(['RFP', 'Call transcript', 'other']);
  });

  it('names what each level means in words', () => {
    const pb = (level: string) => ({ ...PLAYBOOKS[0], level });
    expect([pb('1'), pb('4'), pb('by speaker'), pb('7'), undefined].map(levelWords)).toEqual(['Buyer, binding', 'Our view', 'By speaker', '7', '']);
  });

  it('says a suggestion came from the model only when the model made it', () => {
    expect([doc(1, { proposed: { by: 'model' } }), doc(2, { proposed: { by: 'rules' } })].map(suggestedByModel)).toEqual([true, false]);
  });
});

describe('which buyer document wins', () => {
  const docs = (...over: Record<string, unknown>[]) => over.map((o, i) => doc(i + 1, { confirmed: true, ...o }));
  const two = bid(docs({}, { playbook: 'change-addendum' }, { playbook: 'call-transcript' }));

  it('is offered only with two or more confirmed buyer documents', () => {
    expect(showPrecedence(two)).toBe(true);
    expect(showPrecedence(bid(docs({}, { playbook: 'call-transcript' })))).toBe(false);
    expect(showPrecedence(bid(docs({}, { confirmed: false })))).toBe(false);
    expect(showPrecedence(bid(docs({}, { playbook: 'change-addendum', confirmed: false })))).toBe(false);
    expect(buyerDocs(two).map((d) => d.no)).toEqual([1, 2]);
  });

  it('starts with the later issue first, then what the user set', () => {
    expect(precedenceStart(two)).toEqual(['d2', 'd1']);
    expect(precedenceStart({ ...two, precedence: ['d1', 'd2'] })).toEqual(['d1', 'd2']);
    expect(precedenceStart({ ...two, precedence: ['d1', 'gone'] })).toEqual(['d1', 'd2']);
  });

  it('moves one document up or down and stops at the ends', () => {
    expect(moved(['a', 'b', 'c'], 1, -1)).toEqual(['b', 'a', 'c']);
    expect(moved(['a', 'b', 'c'], 1, 1)).toEqual(['a', 'c', 'b']);
    expect(moved(['a', 'b'], 0, -1)).toEqual(['a', 'b']);
    expect(moved(['a', 'b'], 1, 1)).toEqual(['a', 'b']);
  });
});

describe('the steps', () => {
  const call = (over: Record<string, unknown> = {}) => doc(2, { playbook: 'call-transcript', confirmed: true, ...over });

  it('blocks the documents step until something is confirmed and nothing is missing', () => {
    expect(blockerOf(input(bid([])))).toBe('Add the RFP and anything that came with it.');
    expect(blockerOf(input(bid([doc(1)])))).toBe('Confirm at least one document to continue.');
    expect(blockerOf(input(bid([doc(1, { confirmed: true, missing: ['issue date missing'] })])))).toBe('A confirmed document is missing its issue date or number.');
    expect(blockerOf(input(bid([doc(1, { confirmed: true })]), { uploads: [{ key: 'a', name: 'a', state: 'working', error: '' }] }))).toBe('Reading 1 document...');
    expect(canGoNext(input(bid([doc(1, { confirmed: true })])))).toBe(true);
  });

  it('says how many documents the next step leaves out', () => {
    expect(leftOutNote(input(bid([doc(1, { confirmed: true }), doc(2), doc(3)])))).toBe('2 unconfirmed documents are left out of this run.');
    expect(leftOutNote(input(bid([doc(1, { confirmed: true })])))).toBe('');
  });

  it('needs a name and a customer before anything else', () => {
    const b = bid([], { customer: '' });
    expect(blockerOf(input(b, { step: 'details', customer: ' ' }))).toBe('Add a bid name and a customer to continue.');
    expect(canGoNext(input(b, { step: 'details', customer: 'Albany' }))).toBe(true);
  });

  it('skips the speakers when there is no call, and asks for each call to be confirmed when there is', () => {
    const plain = bid([doc(1, { confirmed: true })]);
    expect(nextStep(plain, 'documents')).toBe('review');
    expect(previousStep(plain, 'review')).toBe('documents');
    expect(nextLabel(plain, 'documents')).toBe('Next: review');
    const withCall = bid([doc(1, { confirmed: true }), call()]);
    expect(nextStep(withCall, 'documents')).toBe('speakers');
    expect(nextLabel(withCall, 'documents')).toBe('Next: speakers');
    expect(blockerOf(input(withCall, { step: 'speakers' }))).toBe('Confirm the speakers of the call.');
    expect(canGoNext(input(bid([doc(1, { confirmed: true }), call({ speakers_confirmed: true })]), { step: 'speakers' }))).toBe(true);
  });

  it('draws the rail: done, current, skipped, and which steps may be opened', () => {
    const rail = railOf(input(bid([doc(1, { confirmed: true })]), { step: 'review' }));
    expect(rail.map((s) => s.state)).toEqual(['done', 'done', 'skipped', 'current', 'todo']);
    expect(rail.map((s) => s.enabled)).toEqual([true, true, true, true, false]);
    const early = railOf(input(bid([], { customer: '' }), { step: 'details', customer: '' }));
    expect(early.map((s) => s.enabled)).toEqual([true, false, false, false, false]);
    const running = railOf(input(bid([doc(1, { confirmed: true })]), { step: 'run', started: true }));
    expect(running.map((s) => s.enabled)).toEqual([true, true, true, true, true]);
    expect(running[3].sub).toBe('Started');
    expect(running[4].sub).toBe('Running');
  });

  it('opens on the run when a job is known, on the details of a new bid, else on the documents', () => {
    expect(firstStep(bid([]), 'job1')).toBe('run');
    expect(firstStep(bid([], { customer: '' }), null)).toBe('details');
    expect(firstStep(bid([doc(1)], { customer: '' }), null)).toBe('documents');
    expect(firstStep(bid([]), null)).toBe('documents');
  });

  it('writes the estimate in short numbers', () => {
    expect([512, 18_400, 1_250_000].map(tokens)).toEqual(['512', '18k', '1.25M']);
  });
});
