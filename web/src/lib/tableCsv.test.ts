import { describe, expect, it } from 'vitest';
import { tableCsv } from './tableCsv';

describe('a table as CSV', () => {
  it('copies as CSV a spreadsheet reads, quotes and commas included', () => {
    expect(tableCsv(['Item', 'Limit'], [['Liability, general', '$1,000,000 "each"']]))
      .toBe('"Item","Limit"\n"Liability, general","$1,000,000 ""each"""');
  });
});
