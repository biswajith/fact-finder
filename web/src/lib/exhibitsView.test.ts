import { describe, expect, it } from 'vitest';
import type { Citation } from '../api/types';
import { citeTag, kindWords, picturesOf, placeWords, tablesOf } from './exhibitsView';

const cite = (id: string, kind: string, picture = '', doc_no = 1): Citation => ({ id, kind, picture, doc_no, text: '' }) as Citation;

describe('exhibits of a fact', () => {
  it('gives each picture once, with the reading lines cited', () => {
    const got = picturesOf([cite('p4.12', 'sentence'), cite('p4.f1.5', 'reading', 'p4.f1'), cite('p4.f1.6', 'reading', 'p4.f1'),
      cite('p2.f1', 'picture', 'p2.f1', 2)]);
    expect(got).toEqual([{ docNo: 1, picture: 'p4.f1', lines: ['p4.f1.5', 'p4.f1.6'] }, { docNo: 2, picture: 'p2.f1', lines: [] }]);
  });
  it('gives one table a document, by its first cited row, with every cited row', () => {
    expect(tablesOf([cite('p8.t1r2', 'table_row'), cite('p7.t2r5', 'table_row'), cite('p3.1', 'sentence'), cite('p1.t1r1', 'table_row', '', 2)]))
      .toEqual([{ docNo: 1, row: 'p8.t1r2', rows: ['p8.t1r2', 'p7.t2r5'] }, { docNo: 2, row: 'p1.t1r1', rows: ['p1.t1r1'] }]);
  });
  it('tags a reading and a table row, not plain text', () => {
    expect([cite('a', 'reading', 'p4.f1'), cite('b', 'table_row'), cite('c', 'sentence')].map(citeTag)).toEqual(['read from a picture', 'table row', '']);
    expect(kindWords('logo_or_decoration')).toBe('logo or decoration');
  });
  it('says "Page 4" for a numbered page and the heading for a Word file', () => {
    expect([placeWords('4'), placeWords('iv'), placeWords('Scope of work')]).toEqual(['Page 4', 'Page iv', 'Scope of work']);
  });
});
