import { describe, expect, it } from 'vitest';
import type { Citation, FactItem } from '../api/types';
import { categoryName, countFacts, countText, docLabels, factsLink, isFiltered, labelOf, pageChoices, pageText, unitLabel, parseFilters, serverQuery, withParams, withoutReplaced } from './factsView';

const fact = (id: string, flags: string[] = []) => ({ fact_id: id, category: 'R', text: id, flags, citations: [] }) as unknown as FactItem['facts'][number];
const item = (...facts: FactItem['facts']): FactItem => ({ kind: 'single', title: '', facts });

describe('category names', () => {
  it("shows the server's name for a code, and the code itself when the list has none", () => {
    expect(categoryName({ B: 'Decider or influencer' }, 'B')).toBe('Decider or influencer');
    expect(categoryName({ B: 'Decider or influencer' }, 'Z')).toBe('Z');
    expect(categoryName({}, 'B')).toBe('B');
  });
});

describe('filters', () => {
  it('reads them from the URL and ignores a view it does not know', () => {
    const f = parseFilters(new URLSearchParams('q=users&cats=D,S&view=Bid&flag=risk&doc=2&replaced=show'));
    expect(f).toEqual({ q: 'users', cats: ['D', 'S'], view: 'Bid', flag: 'risk', doc: '2', showReplaced: true });
    expect(parseFilters(new URLSearchParams('view=Everything')).view).toBe('All');
  });

  it('are asked of the server by its own names, leaving out what does not filter', () => {
    const none = parseFilters(new URLSearchParams());
    expect(serverQuery(none, 60)).toBe('limit=60');
    expect(isFiltered(none)).toBe(false);
    const some = parseFilters(new URLSearchParams('q= users &cats=D,S&view=After%20award&flag=risk&doc=2'));
    expect(serverQuery(some)).toBe('q=users&categories=D%2CS&flags=risk&docs=2&view=After+award');
    expect(serverQuery({ ...some, showReplaced: true })).toBe(serverQuery(some)); // the hide switch is the page's own, never sent
    expect(isFiltered(some)).toBe(true);
  });

  it('change in the URL by key, and an empty value removes the key', () => {
    const q = withParams(new URLSearchParams('cats=D&fact=f_1'), { cats: '', view: 'Bid' });
    expect(q.toString()).toBe('fact=f_1&view=Bid');
  });

  it('make a link into the facts page', () => {
    expect(factsLink('durham', { cats: ['D', 'S'], view: 'Bid' })).toBe('/bids/durham/facts?cats=D%2CS&view=Bid');
    expect(factsLink('durham', { flag: 'risk', view: 'All' })).toBe('/bids/durham/facts?flag=risk');
    expect(factsLink('durham', {})).toBe('/bids/durham/facts');
  });
});

describe('replaced facts', () => {
  it('are dropped from an item, and an item with none left goes', () => {
    const items = [item(fact('a'), fact('b', ['replaced'])), item(fact('c', ['replaced'])), item(fact('d'))];
    const kept = withoutReplaced(items);
    expect(kept.map((i) => i.facts.map((f) => f.fact_id))).toEqual([['a'], ['d']]);
    expect(countFacts(kept)).toBe(2);
  });
});

describe('wording', () => {
  it('leaves page 0 out, for a call or notes have no pages', () => {
    expect(pageText({ page: 8, page_label: '8' })).toBe('page 8');
    expect(pageText({ page: 0, page_label: '0' })).toBe('');
    expect(pageText(undefined)).toBe('');
  });

  it('names a document by its short label', () => {
    const labels = docLabels([{ no: 3, label: 'Addendum 1' }]);
    expect(labelOf(labels, 3)).toBe('Addendum 1');
    expect(labelOf(labels, 9)).toBe('Document 9');
  });
});

describe('pageChoices', () => {
  const cite = (doc_no: number, page: number | null, page_label = '') => ({ doc_no, page, page_label }) as unknown as Citation;
  const labels = docLabels([{ no: 3, label: 'RFP' }, { no: 1, label: 'Notes' }]);

  it('lists each cited page once, only in documents that have a PDF, named by the document and the page label', () => {
    const got = pageChoices([cite(3, 8, 'viii'), cite(3, 8, 'viii'), cite(3, 9), cite(1, 2), cite(3, 0), cite(3, null)], new Set([3]), labels);
    expect(got).toEqual([
      { key: '3:8', docNo: 3, page: 8, name: 'RFP, page viii' },
      { key: '3:9', docNo: 3, page: 9, name: 'RFP, page 9' },
    ]);
  });

  it('is empty when no cited document has a PDF', () => {
    expect(pageChoices([cite(1, 2)], new Set(), labels)).toEqual([]);
  });
});

describe('countText', () => {
  it('says how many of the total are shown while more pages remain', () => {
    expect(countText(77, 481, true, false)).toBe('Showing 77 of 481 facts.');
    expect(countText(5, 12, true, true)).toBe('Showing 5 of 12 facts that match.');
  });
  it('gives the plain count once everything is shown', () => {
    expect(countText(1, 1, false, false)).toBe('1 fact.');
    expect(countText(3, 3, false, true)).toBe('3 facts match.');
  });
});

describe('unitLabel', () => {
  const labels = docLabels([{ no: 3, label: 'RFP' }]);
  const c = (o: Partial<Citation>) => ({ doc_no: 3, id: '', page: null, page_label: '', ...o }) as unknown as Citation;
  it('is the document label and the unit ID', () => {
    expect(unitLabel(c({ id: 'p7.6', page: 7, page_label: 'ix' }), labels)).toBe('RFP p7.6');
  });
  it('falls back to the label and the page, then to nothing', () => {
    expect(unitLabel(c({ page: 7, page_label: 'ix' }), labels)).toBe('RFP page ix');
    expect(unitLabel(c({}), labels)).toBeNull();
    expect(unitLabel(undefined, labels)).toBeNull();
  });
  it('names an unknown document by its number', () => {
    expect(unitLabel(c({ doc_no: 9, id: 'p1.1' }), labels)).toBe('Document 9 p1.1');
  });
});
