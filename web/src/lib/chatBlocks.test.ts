import { describe, expect, it } from 'vitest';
import { splitBlocks } from './chatBlocks';

const A = 'f_0123456789';
const B = 'f_abcdef0123';
const U = 'u_00ff00ff00';

describe('splitBlocks', () => {
  it('returns plain text as one part', () => {
    expect(splitBlocks('Just words.\n\nMore.')).toEqual([{ kind: 'text', text: 'Just words.\n\nMore.' }]);
    expect(splitBlocks('')).toEqual([]);
  });

  it('turns a source token alone on its line into a block', () => {
    expect(splitBlocks(`It is on page 4.\n[[source:${A}]]\nNext.`)).toEqual([
      { kind: 'text', text: 'It is on page 4.' },
      { kind: 'source', factId: A },
      { kind: 'text', text: 'Next.' },
    ]);
  });

  it('turns a summary token alone on its line into a block, and one inside a sentence onto its own line', () => {
    expect(splitBlocks('Here it is.\n[[summary:w_0123456789]]')).toEqual([
      { kind: 'text', text: 'Here it is.' },
      { kind: 'summary', writeupId: 'w_0123456789' },
    ]);
    expect(splitBlocks('Here it is: [[summary:w_0123456789]]')).toEqual([
      { kind: 'text', text: 'Here it is:' },
      { kind: 'summary', writeupId: 'w_0123456789' },
    ]);
    expect(splitBlocks('[[summary:w_notanid]]')).toEqual([{ kind: 'text', text: '[[summary:w_notanid]]' }]);
  });
  it('turns a chart token into a block, on its own line even when written inside a sentence', () => {
    expect(splitBlocks('Users by year: [[chart:c_0123456789]]')).toEqual([
      { kind: 'text', text: 'Users by year:' },
      { kind: 'chart', chartId: 'c_0123456789' },
    ]);
    expect(splitBlocks('[[chart:w_0123456789]]')).toEqual([{ kind: 'text', text: '[[chart:w_0123456789]]' }]);
  });
  it('turns a table token into a block, on its own line even when written inside a sentence', () => {
    expect(splitBlocks('The dates: [[table:t_0123456789]]')).toEqual([
      { kind: 'text', text: 'The dates:' },
      { kind: 'table', tableId: 't_0123456789' },
    ]);
    expect(splitBlocks('[[table:c_0123456789]]')).toEqual([{ kind: 'text', text: '[[table:c_0123456789]]' }]);
    expect(splitBlocks('[[table:t_0123456789]]', { streaming: true })).toEqual([]);
  });
  it('turns a calendar token into a block, on its own line even when written inside a sentence, and holds it back while streaming', () => {
    expect(splitBlocks('Add them to Outlook: [[calendar:k_0123456789]]')).toEqual([
      { kind: 'text', text: 'Add them to Outlook:' },
      { kind: 'calendar', calendarId: 'k_0123456789' },
    ]);
    expect(splitBlocks('[[calendar:t_0123456789]]')).toEqual([{ kind: 'text', text: '[[calendar:t_0123456789]]' }]);
    expect(splitBlocks('[[calendar:k_xyz]]')).toEqual([{ kind: 'text', text: '[[calendar:k_xyz]]' }]);
    expect(splitBlocks('[[calendar:k_0123456789]]', { streaming: true })).toEqual([]);
  });
  it('turns an outline token into a block, on its own line even when written inside a sentence, and holds it back while streaming', () => {
    expect(splitBlocks('Here is the outline: [[outline:o_0123456789]]')).toEqual([
      { kind: 'text', text: 'Here is the outline:' },
      { kind: 'outline', outlineId: 'o_0123456789' },
    ]);
    expect(splitBlocks('[[outline:k_0123456789]]')).toEqual([{ kind: 'text', text: '[[outline:k_0123456789]]' }]);
    expect(splitBlocks('[[outline:o_xyz]]')).toEqual([{ kind: 'text', text: '[[outline:o_xyz]]' }]);
    expect(splitBlocks('[[outline:o_0123456789]]', { streaming: true })).toEqual([]);
  });
  it('turns a timeline token into a block, accepting user-added ids and spaces around it', () => {
    expect(splitBlocks(`Dates:\n  [[timeline:${A},${U},${B}]]  `)).toEqual([
      { kind: 'text', text: 'Dates:' },
      { kind: 'timeline', factIds: [A, U, B] },
    ]);
  });

  it('gives a token written inside a sentence a line of its own', () => {
    expect(splitBlocks(`See it here. [[source:${A}]]`)).toEqual([
      { kind: 'text', text: 'See it here.' },
      { kind: 'source', factId: A },
    ]);
  });

  it('keeps malformed tokens as text', () => {
    const t = ['[[source:f_12]]', `[[source:${A},${B}]]`, `[[timeline:${A}]]`, `[[timeline:${A},]]`, `[[timeline:${A},${B}`, '[[chart:1]]', `[source:${A}]`].join('\n');
    expect(splitBlocks(t)).toEqual([{ kind: 'text', text: t }]);
  });

  it('allows at most 12 ids in a timeline', () => {
    const ids = Array.from({ length: 13 }, (_, i) => `f_${String(i).padStart(10, '0')}`);
    expect(splitBlocks(`[[timeline:${ids.join(',')}]]`)[0].kind).toBe('text');
    expect(splitBlocks(`[[timeline:${ids.slice(0, 12).join(',')}]]`)[0].kind).toBe('timeline');
  });

  it('leaves tokens inside a code fence alone', () => {
    const t = `\`\`\`\n[[source:${A}]]\n\`\`\``;
    expect(splitBlocks(t)).toEqual([{ kind: 'text', text: t }]);
  });

  it('holds back an unfinished last line that starts with [[ while streaming', () => {
    expect(splitBlocks('Answer.\n[[sour', { streaming: true })).toEqual([{ kind: 'text', text: 'Answer.' }]);
    expect(splitBlocks(`Answer.\n[[source:${A}]]`, { streaming: true })).toEqual([{ kind: 'text', text: 'Answer.' }]);
    expect(splitBlocks(`Answer.\n[[source:${A}]]\n`, { streaming: true })).toEqual([
      { kind: 'text', text: 'Answer.' },
      { kind: 'source', factId: A },
    ]);
    expect(splitBlocks('Answer.\n[[sour')).toEqual([{ kind: 'text', text: 'Answer.\n[[sour' }]);
  });

  it('shows an unfinished last line that does not start with [[', () => {
    expect(splitBlocks('Answer [[sour', { streaming: true })).toEqual([{ kind: 'text', text: 'Answer [[sour' }]);
  });

  it('reads a [[more:...]] line as a button with its label', () => {
    expect(splitBlocks('Yes, ten items.\n[[more:Show the ten items]]')).toEqual([
      { kind: 'text', text: 'Yes, ten items.' },
      { kind: 'more', label: 'Show the ten items' },
    ]);
  });

  it('keeps a [[more:...]] label that is not valid as text', () => {
    for (const label of ['Show', 'List the items', 'Show the <b>items</b>', 'Show the ten items of the proposal format list', 'Show everything the proposal format has in it']) {
      expect(splitBlocks(`[[more:${label}]]`)).toEqual([{ kind: 'text', text: `[[more:${label}]]` }]);
    }
  });

  it('cuts a [[more:...]] marker out of a sentence onto its own line', () => {
    expect(splitBlocks('Yes. [[more:Show the items]]')[1]).toEqual({ kind: 'more', label: 'Show the items' });
  });
});
