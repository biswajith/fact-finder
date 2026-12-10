import { describe, expect, it } from 'vitest';
import { firstLine } from './firstLine';

describe('the closed card line', () => {
  it('is the first sentence', () => {
    expect(firstLine('The vendor must register by 3 May. Late bids are refused.')).toBe('The vendor must register by 3 May.');
  });
  it('is plain text: no markdown, links keep their words', () => {
    expect(firstLine('## **Payment** is due in [30 days](https://example.test/x) of the `invoice`.')).toBe('Payment is due in 30 days of the invoice.');
    expect(firstLine('- First item here\n- Second item')).toBe('First item here');
  });
  it('drops citation markers and block markers', () => {
    expect(firstLine('[[chart:bid_1/c_0123456789]]\n\nThree gates apply [bid_1/f_ab12] before award.')).toBe('Three gates apply before award.');
  });
  it('skips tables and code to the first line with words', () => {
    expect(firstLine('| a | b |\n|---|---|\n| 1 | 2 |\n\n```\ncode\n```\nNotes follow the table.')).toBe('Notes follow the table.');
  });
  it('is cut at a word with an ellipsis when too long', () => {
    const out = firstLine(`${'word '.repeat(60)}end`);
    expect(out.length).toBeLessThanOrEqual(141);
    expect(out.endsWith('word…')).toBe(true);
  });
  it('is empty when there is nothing to say', () => {
    expect(firstLine('')).toBe('');
    expect(firstLine('[[table:bid_1/t_0123456789]]')).toBe('');
  });
});
