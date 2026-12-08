// When the person last had the home page open: "Since your last visit" starts there. Kept in the browser, no React here.
const KEY = 'rfp-facts:last-visit';
const FIRST_VISIT_DAYS = 7;

type Store = Pick<Storage, 'getItem' | 'setItem'>;

/** The ISO time to brief from: the stored last visit, or seven days back on a first visit (or when what is stored is not a time). */
export function readSince(store: Store | null, now: Date = new Date()): string {
  const stored = store?.getItem(KEY) ?? '';
  const t = new Date(stored);
  return stored && !Number.isNaN(t.getTime()) && t <= now ? t.toISOString() : new Date(now.getTime() - FIRST_VISIT_DAYS * 86_400_000).toISOString();
}

export function writeVisit(store: Store | null, now: Date = new Date()): void {
  store?.setItem(KEY, now.toISOString());
}

/** The browser's storage, or null where it is blocked. */
export function browserStore(): Store | null {
  try { return window.localStorage; } catch { return null; }
}
