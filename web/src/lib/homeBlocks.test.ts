import { describe, expect, it } from 'vitest';
import { citeOf, linkifyCites, splitHomeBlocks } from './homeBlocks';

describe('splitHomeBlocks', () => {
  it('splits text, source and open parts in order', () => {
    const t = 'Due 5 Mar.\n[[source:durham/f_0123456789]]\nAfter that.\n[[open:caldera]]';
    expect(splitHomeBlocks(t)).toEqual([
      { kind: 'text', text: 'Due 5 Mar.' },
      { kind: 'source', bid: 'durham', factId: 'f_0123456789' },
      { kind: 'text', text: 'After that.' },
      { kind: 'open', bid: 'caldera' },
    ]);
  });
  it('gives a marker inside a sentence its own part', () => {
    expect(splitHomeBlocks('Payment is net 30 [[source:a/f_1]] in both.')).toEqual([
      { kind: 'text', text: 'Payment is net 30' },
      { kind: 'source', bid: 'a', factId: 'f_1' },
      { kind: 'text', text: ' in both.' },
    ]);
  });
  it('drops unknown and malformed markers and keeps the words around them', () => {
    expect(splitHomeBlocks('A [[chart:c_0123456789]] b [[source:nobid]] c [[open:two words]]')).toEqual([{ kind: 'text', text: 'A  b  c' }]);
  });
  it('parses an output with its bid', () => {
    const t = '[[chart:durham/c_0123456789]]\n[[calendar:a-1/k_abcdef0123]]\n[[table:a/t_0123456789]]\n[[summary:b/w_0123456789]]';
    expect(splitHomeBlocks(t)).toEqual([
      { kind: 'output', output: 'chart', bid: 'durham', id: 'c_0123456789' },
      { kind: 'output', output: 'calendar', bid: 'a-1', id: 'k_abcdef0123' },
      { kind: 'output', output: 'table', bid: 'a', id: 't_0123456789' },
      { kind: 'output', output: 'summary', bid: 'b', id: 'w_0123456789' },
    ]);
  });
  it('drops an output with an unknown kind, no bid, the wrong id letter or a malformed id', () => {
    const t = 'A [[map:a/c_0123456789]] b [[chart:c_0123456789]] c [[chart:a/t_0123456789]] d [[table:a/t_01]] e [[summary:a/]] f [[chart:/c_0123456789]]';
    expect(splitHomeBlocks(t)).toEqual([{ kind: 'text', text: 'A  b  c  d  e  f' }]);
  });
  it('keeps a marker in a code fence as text', () => {
    const t = '```\n[[open:durham]]\n```';
    expect(splitHomeBlocks(t)).toEqual([{ kind: 'text', text: t }]);
  });
  it('holds back an unfinished marker while streaming', () => {
    expect(splitHomeBlocks('Read this [[source:durham/f_', { streaming: true })).toEqual([{ kind: 'text', text: 'Read this' }]);
    expect(splitHomeBlocks('Net 30 [durham/f_ab', { streaming: true })).toEqual([{ kind: 'text', text: 'Net 30' }]);
    expect(splitHomeBlocks('Read this [[source:durham/f_', {})).toEqual([{ kind: 'text', text: 'Read this [[source:durham/f_' }]);
  });
});

describe('linkifyCites', () => {
  it('turns inline cites into cite links', () => {
    expect(linkifyCites('Net 30 [durham/f_abc123] and [caldera/f_def456].')).toBe('Net 30 [](cite:durham/f_abc123) and [](cite:caldera/f_def456).');
  });
  it('leaves code, plain fact ids and double brackets alone', () => {
    expect(linkifyCites('`[a/f_1]` [f_1] [[a/f_1]]')).toBe('`[a/f_1]` [f_1] [[a/f_1]]');
  });
});

describe('citeOf', () => {
  it('reads a cite link', () => {
    expect(citeOf('cite:durham/f_1')).toEqual({ bid: 'durham', factId: 'f_1' });
    expect(citeOf('https://x')).toBeNull();
    expect(citeOf(undefined)).toBeNull();
  });
});
