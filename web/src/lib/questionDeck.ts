// The question deck's moves, kept apart from the drawing so they can be tested: which question comes next, and where to stand when some vanish.

/** The index of the next question not done after `from`, going round to the start; -1 when every other one is done. `from` itself is never the answer. */
export function nextTodo(ids: string[], done: ReadonlySet<string>, from: number): number {
  for (let step = 1; step < ids.length; step++) {
    const i = (from + step) % ids.length;
    if (!done.has(ids[i])) return i;
  }
  return -1;
}

/** `i` held inside 0..n-1 (0 for an empty list). */
export const clampIndex = (i: number, n: number): number => Math.max(0, Math.min(i, n - 1));

/** Where the deck stands now: the place of the question `id` it was on, or (when that one has gone) the old place held inside the new list. */
export function currentIndex(ids: string[], id: string | null, lastIndex: number): number {
  const at = id === null ? -1 : ids.indexOf(id);
  return at >= 0 ? at : clampIndex(lastIndex, ids.length);
}
