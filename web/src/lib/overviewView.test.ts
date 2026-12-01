import { describe, expect, it } from 'vitest';
import type { Section, SummaryRow } from '../api/blobs';
import { OPEN_BY_DEFAULT, datedRows, dayWords, needsWriting, showFactsLink, sourcesOf, tilesOf } from './overviewView';

const section = (key: string, over: Partial<Section> = {}): Section => ({ key, title: key, codes: ['D'], rows: [{ row: 'a', text: 't', page: '1', fact_ids: [], checked: true }], source: 'app', generated_at: '', stale: false, updating: false, fact_count: 1, uncovered: [], ...over });
const row = (day: string): SummaryRow => ({ row: day, text: 'x', page: '1', fact_ids: [], checked: true });

describe('the cards', () => {
  it('start open only for Key dates, Submission and Go/no-go', () => {
    expect(OPEN_BY_DEFAULT).toEqual(['dates', 'submission', 'gates']);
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

  it('words a day as it is written, whatever the time zone', () => {
    expect(dayWords('2024-05-10')).toBe('10 May 2024');
    expect(dayWords('2024-12-31')).toBe('31 Dec 2024');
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
