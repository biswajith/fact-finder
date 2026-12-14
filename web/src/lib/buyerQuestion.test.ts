import { describe, expect, it } from 'vitest';
import type { Conflict } from '../api/types';
import { buyerQuestion, pageOf, placeLine } from './buyerQuestion';

const src = (doc_no: number, doc_label: string, section: string, page: string) => ({ doc_no, doc_label, section, page, fact_id: 'f', text: '', said: '' });
const conflict = (title: string, sources: ReturnType<typeof src>[]) => ({ title, sources }) as unknown as Pick<Conflict, 'title' | 'sources'>;

describe('placeLine', () => {
  it('leaves out page 0, which a call or notes have', () => {
    expect(placeLine(src(2, 'Call 24 Jul', '', '0'))).toBe('Call 24 Jul');
    expect(pageOf(src(2, 'Call 24 Jul', '', '0'))).toBe('');
  });
  it('joins document, section and page, leaving out what is not known', () => {
    expect(placeLine(src(1, 'RFP', '3.17 Proposal Format', '14'))).toBe('RFP · 3.17 Proposal Format · page 14');
    expect(placeLine(src(1, 'RFP', '', ''))).toBe('RFP');
    expect(placeLine(src(1, 'RFP', '', '9'))).toBe('RFP · page 9');
  });
});

describe('buyerQuestion', () => {
  it('writes the title as a sentence, the places, and the request to confirm', () => {
    const c = conflict('Two forms are named for the bid', [src(1, 'RFP', '3.10 UBE Participation', '11'), src(1, 'RFP', '3.17 Proposal Format', '14')]);
    expect(buyerQuestion(c)).toBe('Two forms are named for the bid. See 3.10 UBE Participation, page 11; 3.17 Proposal Format, page 14. Please confirm which is correct.');
  });
  it('names the document of each place only when the sources span more than one document', () => {
    const c = conflict('The date differs?', [src(1, 'RFP', '2.1 Dates', '4'), src(2, 'Addendum 1', '', '1')]);
    expect(buyerQuestion(c)).toBe('The date differs? See RFP, 2.1 Dates, page 4; Addendum 1, page 1. Please confirm which is correct.');
  });
  it('does not add a full stop after a title that was cut with an ellipsis', () => {
    expect(buyerQuestion(conflict('The dates are TBD; the team will…', []))).toBe('The dates are TBD; the team will… Please confirm which is correct.');
  });
  it('names a place stated twice once, and skips the places when no source has one', () => {
    expect(buyerQuestion(conflict('Same place', [src(1, 'RFP', '1 A', '2'), src(1, 'RFP', '1 A', '2')]))).toBe('Same place. See 1 A, page 2. Please confirm which is correct.');
    expect(buyerQuestion(conflict('No places', [src(1, 'RFP', '', '')]))).toBe('No places. Please confirm which is correct.');
    expect(buyerQuestion(conflict('  ', []))).toBe('Please confirm which is correct.');
  });
});

const place = (doc_label: string, section: string, page: string, unit_id = 'p1.1') => ({ doc_label, section, page, unit_id, text: 'x' });
const sided = (...sides: [string, ReturnType<typeof place>[]][]) =>
  ({ title: 'Two due dates', sources: [], sides: sides.map(([text, places]) => ({ text, places })) }) as unknown as Parameters<typeof buyerQuestion>[0];

describe('buyerQuestion with sides', () => {
  it('says what each side states and where, then asks which is correct', () => {
    const c = sided(['proposals are due 1 June', [place('RFP', '2.1 Schedule', '3'), place('RFP', '5.4 Term', '9')]], ['proposals are due 15 June.', [place('RFP', '7.2 Dates', '12')]]);
    expect(buyerQuestion(c)).toBe('2.1 Schedule (page 3) and 5.4 Term (page 9) say proposals are due 1 June; 7.2 Dates (page 12) says proposals are due 15 June. Please confirm which is correct.');
  });
  it('names the document of each place only when the sides span more than one document', () => {
    const c = sided(['the fee is 5%', [place('RFP', '4 Fees', '6')]], ['the fee is 7%', [place('Addendum 1', '', '1')]]);
    expect(buyerQuestion(c)).toBe('RFP, 4 Fees (page 6) says the fee is 5%; Addendum 1 (page 1) says the fee is 7%. Please confirm which is correct.');
  });
  it('lists three places, names a place once, and leaves out a page that is not known', () => {
    const c = sided(['a', [place('RFP', 'A', '1'), place('RFP', 'A', '1', 'p1.2'), place('RFP', 'B', '0'), place('RFP', 'C', '2')]], ['b', [place('RFP', '', '')]]);
    expect(buyerQuestion(c)).toBe('A (page 1), B and C (page 2) say a; A part of the document says b. Please confirm which is correct.');
  });
  it('is the old draft for a conflict without sides, or with fewer than two', () => {
    expect(buyerQuestion({ ...sided(), sources: [src(1, 'RFP', '1 A', '2')] } as never)).toBe('Two due dates. See 1 A, page 2. Please confirm which is correct.');
    expect(buyerQuestion(sided(['only', [place('RFP', 'A', '1')]]))).toBe('Two due dates. Please confirm which is correct.');
  });
});
