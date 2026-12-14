import { useCallback, useSyncExternalStore } from 'react';
import { useRules } from '../api/companyQueries';

const KEY = 'actingAs';
/** The picker's key for "No role". */
export const NO_ROLE = '__none__';

const listeners = new Set<() => void>();
const subscribe = (fn: () => void) => {
  listeners.add(fn);
  window.addEventListener('storage', fn);
  return () => { listeners.delete(fn); window.removeEventListener('storage', fn); };
};
const store = (): Storage | null => {
  try { return window.localStorage; } catch { return null; }
};
const read = (): string | null => store()?.getItem(KEY) ?? null;

/**
 * The role the person says they act as: `[role, setRole]`. There is no sign-in in this concept, so it is a choice kept in the
 * browser (`localStorage`, key `actingAs`). A role no company rule uses any more reads as no role (null).
 */
export function useActingAs(): [string | null, (role: string | null) => void] {
  const stored = useSyncExternalStore(subscribe, read, () => null);
  const roles = useRules().data?.approvers.map((a) => a.role);
  const role = stored !== null && roles?.includes(stored) ? stored : null;
  const setRole = useCallback((next: string | null) => {
    if (next === null) store()?.removeItem(KEY); else store()?.setItem(KEY, next);
    listeners.forEach((fn) => fn());
  }, []);
  return [role, setRole];
}
