import { describe, expect, it } from 'vitest';
import type { Section, SummaryRow } from '../api/blobs';
import { ROWS_SHOWN, cardExhibits, tableNumber, tablePage, datedRows, listItems, nextIndex, todayIso, needsWriting, showFactsLink, sourcesOf, tilesOf } from './overviewView';

const section = (key: string, over: Partial<Section> = {}): Section => ({ key, title: key, codes: ['D'], rows: [{ row: 'a', text: 't', page: '1', fact_ids: [], checked: true }], source: 'app', generated_at: '', stale: false, updating: false, fact_count: 1, uncovered: [], ...over });
const row = (day: string): SummaryRow => ({ row: day, text: 'x', page: '1', fact_ids: [], checked: true });

describe('the cards', () => {
  it('show four rows before "Show more"', () => {
    expect(ROWS_SHOWN).toBe(4);
  });

  it('draw a row of three or more items as a list, and a sentence as it is', () => {
    expect(listItems('SOC 2 report; hosted in the US; single sign-on')).toEqual(['SOC 2 report', 'hosted in the US', 'single sign-on']);
    expect(listItems('Faster answers; traceable content; and a better win rate.')).toEqual(['Faster answers', 'traceable content', 'a better win rate']);
    expect(listItems('Net 60; prices valid 180 days')).toBeNull();
    expect(listItems('Proposals are due 2026-11-20')).toBeNull();
  });

  it('read a table row as its page and its number on the page', () => {
    expect([tablePage('p2.t7r1'), tableNumber('p2.t7r1')]).toEqual(['2', '7']);
  });

  it('cite each table and picture once, however many rows cite it', () => {
    const t = (r: string, doc = 1) => ({ kind: 'table' as const, doc_no: doc, row: r, rows_cited: 2 });
    const rows: SummaryRow[] = [
      { ...row('a'), exhibits: [t('p10.t1r1')] },
      { ...row('b'), exhibits: [t('p10.t1r3'), t('p10.t1r1', 4), { kind: 'picture', doc_no: 1, picture: 'x', page_label: '3' }] },
      { ...row('c'), exhibits: [t('p11.t1r1')] },
    ];
    expect(cardExhibits(rows).map((e) => (e.kind === 'table' ? `${e.doc_no}:${e.row}` : e.picture))).toEqual(['1:p10.t1r1', '4:p10.t1r1', 'x', '1:p11.t1r1']);
  });

  it('say when a section needs writing', () => {
    expect(needsWriting([section('a'), section('b')])).toBe(false);
    expect(needsWriting([section('a'), section('b', { stale: true })])).toBe(true);
    expect(needsWriting([section('a', { rows: [] })])).toBe(true);
  });
});

describe('Key dates', () => {
  it('draws the rows that have a day and leaves out "TBD"', () => {
    expect(datedRows([row('2024-05-10'), row('TBD'), row('2024-06-01 to 2024-06-05')]).map((r) => r.row)).toEqual(['2024-05-10']);
  });
  it('marks the first day not yet passed as next, today included', () => {
    const rows = [row('2026-10-20'), row('2026-12-04'), row('2026-12-07')];
    expect([nextIndex(rows, '2026-12-01'), nextIndex(rows, '2026-12-04'), nextIndex(rows, '2026-12-05'), nextIndex(rows, '2027-01-01')]).toEqual([1, 1, 2, -1]);
  });
  it("writes today in the reader's own day", () => {
    expect(todayIso(new Date(2026, 0, 5, 23, 30))).toBe('2026-01-05');
  });
});

describe('tiles and links', () => {
  it('link the flags and the conflicts to where they are listed, in the chosen view', () => {
    const tiles = tilesOf('durham', 'Bid', 4, { risk: 3, mandatory: 2, unclear: 1 });
    expect(tiles.map((t) => [t.label, t.n])).toEqual([['Open conflicts', 4], ['Risks', 3], ['Mandatory', 2], ['Unclear', 1]]);
    expect(tiles[0].to).toBe('/bids/durham/conflicts');
    expect(tiles[1].to).toBe('/bids/durham/facts?flag=risk&view=Bid');
    expect(tilesOf('durham', 'All', 0, { risk: 0, mandatory: 0, unclear: 0 })[2].to).toBe('/bids/durham/facts?flag=mandatory');
  });

  it("link a card to the facts of its categories", () => {
    expect(showFactsLink('durham', { codes: ['D', 'S'] }, 'After award')).toBe('/bids/durham/facts?cats=D%2CS&view=After+award');
  });
});

describe('sources', () => {
  it('keeps the first two places and counts the rest', () => {
    expect(sourcesOf('1. Intro; 3. Scope; 5. Format; 0')).toEqual({ shown: '1. Intro; 3. Scope', more: 1, all: '1. Intro; 3. Scope; 5. Format' });
  });
  it('marks a bare number as a page', () => {
    expect(sourcesOf('1; 1. Introduction').shown).toBe('p. 1; 1. Introduction');
  });
  it('is empty for a document without pages', () => {
    expect(sourcesOf('0')).toEqual({ shown: '', more: 0, all: '' });
  });
});
