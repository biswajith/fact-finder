// Saving the planning fields: one call to the planning route per change, and what went wrong when it refuses.
import { useCallback } from 'react';
import { useSetOutlinePlanning } from '../api/outlineQueries';
import type { OutlinePlanningInput } from '../api/types';
import { bulkBody, type Field } from '../lib/outlinePlan';

export interface Saver {
  /** Sets `field` to `value` on the sections `keys`; true when it was saved, false when the route refused (see `error`). */
  save: (keys: string[], field: Field, value: string) => Promise<boolean>;
  /** Sends these calls in order and stops at the first the route refuses. */
  saveAll: (bodies: OutlinePlanningInput[]) => Promise<boolean>;
  error: unknown;
}

export function usePlanSave(bid: string): Saver {
  const { mutateAsync, error } = useSetOutlinePlanning(bid);
  const saveAll = useCallback(async (bodies: OutlinePlanningInput[]): Promise<boolean> => {
    try { for (const b of bodies) await mutateAsync(b); return true; } catch { return false; }
  }, [mutateAsync]);
  const save = useCallback((keys: string[], field: Field, value: string) => saveAll([bulkBody(field, keys, value)]), [saveAll]);
  return { save, saveAll, error };
}
