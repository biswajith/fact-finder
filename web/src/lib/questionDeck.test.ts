import { describe, expect, it } from 'vitest';
import { clampIndex, currentIndex, nextTodo } from './questionDeck';

describe('nextTodo', () => {
  const ids = ['a', 'b', 'c', 'd'];
  it('goes to the next one not done', () => expect(nextTodo(ids, new Set(['b']), 0)).toBe(2));
  it('goes round to the start', () => expect(nextTodo(ids, new Set(['d']), 2)).toBe(0));
  it('skips the ones done and never answers with the one it starts from', () => expect(nextTodo(ids, new Set(['b', 'c', 'd']), 0)).toBe(-1));
  it('is -1 for one question or none', () => { expect(nextTodo(['a'], new Set(), 0)).toBe(-1); expect(nextTodo([], new Set(), 0)).toBe(-1); });
});

describe('clampIndex and currentIndex', () => {
  it('holds an index inside the list', () => { expect(clampIndex(5, 3)).toBe(2); expect(clampIndex(-1, 3)).toBe(0); expect(clampIndex(2, 0)).toBe(0); });
  it('follows the question by its id when others vanish', () => expect(currentIndex(['b', 'c'], 'c', 2)).toBe(1));
  it('keeps the old place, held inside the list, when the question itself has gone', () => {
    expect(currentIndex(['a', 'b'], 'c', 2)).toBe(1);
    expect(currentIndex(['a', 'b', 'c'], 'x', 1)).toBe(1);
    expect(currentIndex([], 'x', 4)).toBe(0);
  });
});
