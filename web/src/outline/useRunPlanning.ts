// The planning fields while the outline is made. The route that saves them works on the stored outline, which does not exist yet (or is the
// one being replaced), so what is typed during a run is kept in page state, drawn on the sections as it will be, and sent when the new
// outline is stored. After that the fields save as always. If the run ends without a new outline (it failed), the typed values are dropped.
import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from 'react';
import type { OutlinePage as Stored, OutlinePlanningInput } from '../api/types';
import { addEdits, flushBodies, hasEdits, withEdits, type Edits } from '../lib/outlineEdits';
import type { LiveState } from '../lib/outlineLive';
import { bulkBody, type Field } from '../lib/outlinePlan';
import { usePlanSave, type Saver } from './usePlanSave';
import type { Run } from './useLiveOutline';

/** What is known about the run that just ended or is going: the outline stored when it began, whether it made one anew, when it ended (null
 *  while it goes, and once what was typed is saved), and whether that is being sent. */
interface Mark { id: string; full: boolean; endedAt: number | null; flushing: boolean }

/** What is kept between one run and the saving of what was typed in it. The page holds it above the outline's own view, which is not
 *  shown for the moment between the end of a first make and the arrival of the outline it stored. */
export interface PlanningHold { edits: Edits; setEdits: Dispatch<SetStateAction<Edits>>; mark: Mark; setMark: Dispatch<SetStateAction<Mark>> }

export function usePlanningHold(): PlanningHold {
  const [edits, setEdits] = useState<Edits>({});
  const [mark, setMark] = useState<Mark>({ id: '', full: false, endedAt: null, flushing: false });
  return { edits, setEdits, mark, setMark };
}

/** `live` is the page to draw; the result is that page with the typed values on it, and the saver the page's fields use. `fetchedAt` is when the
 *  stored outline was last read. */
export function useRunPlanning(hold: PlanningHold, bid: string, stored: Stored | null, fetchedAt: number, run: Run | null, live: LiveState): { o: LiveState; saver: Saver } {
  const real = usePlanSave(bid);
  const { saveAll: send } = real;
  const { edits, setEdits, mark, setMark } = hold;
  const running = run !== null;
  const holding = running || hasEdits(edits);
  const storedId = stored?.id ?? '';

  // Only the start and the end of a run matter here; the outline stored as it begins is the one it may replace.
  useEffect(() => {
    if (running) setMark({ id: storedId, full: false, endedAt: null, flushing: false });
    else setMark((m) => (m.endedAt === null ? { ...m, endedAt: Date.now() } : m));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [running]);
  const full = run?.facts.full === true;
  useEffect(() => { if (full) setMark((m) => (m.full ? m : { ...m, full: true })); }, [full, setMark]);

  useEffect(() => {
    if (running || !hasEdits(edits) || mark.endedAt === null || mark.flushing || !stored) return;
    const remade = stored.id !== mark.id;
    if (!remade && fetchedAt <= mark.endedAt) return;
    setMark((m) => ({ ...m, flushing: true }));
    const bodies = mark.full && !remade ? [] : flushBodies(edits, stored.parts.map((p) => p.key));
    void send(bodies).finally(() => { setMark((m) => ({ ...m, endedAt: null, flushing: false })); setEdits({}); });
  }, [running, edits, stored, fetchedAt, send, mark, setMark, setEdits]);

  const saveAll = useCallback(async (bodies: OutlinePlanningInput[]): Promise<boolean> => {
    if (!holding) return send(bodies);
    setEdits((e) => bodies.reduce((out, b) => addEdits(out, b.parts, b.set as Partial<Record<Field, string>>), e));
    return true;
  }, [holding, send, setEdits]);
  const save = useCallback((keys: string[], field: Field, value: string) => saveAll([bulkBody(field, keys, value)]), [saveAll]);
  return { o: withEdits(live, edits), saver: { save, saveAll, error: real.error } };
}
