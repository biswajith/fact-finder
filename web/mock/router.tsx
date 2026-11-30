import { createContext, useCallback, useContext, useEffect, useMemo, useState, type AnchorHTMLAttributes, type ReactNode } from 'react';

/** A history router just big enough for the mock: the path decides the page, the query string holds the filters and the open fact. */
interface Route { path: string; query: URLSearchParams; go: (to: string, opts?: { replace?: boolean }) => void }

const Ctx = createContext<Route | null>(null);
const here = () => ({ path: window.location.pathname, search: window.location.search });

export function Router({ children }: { children: ReactNode }) {
  const [at, setAt] = useState(here);
  useEffect(() => {
    const on = () => setAt(here());
    window.addEventListener('popstate', on);
    return () => window.removeEventListener('popstate', on);
  }, []);
  const go = useCallback((to: string, opts?: { replace?: boolean }) => {
    if (opts?.replace) window.history.replaceState(null, '', to);
    else window.history.pushState(null, '', to);
    setAt(here());
  }, []);
  const value = useMemo(() => ({ path: at.path, query: new URLSearchParams(at.search), go }), [at, go]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useRoute(): Route {
  const r = useContext(Ctx);
  if (!r) throw new Error('useRoute outside Router');
  return r;
}

/** A path with its query string; an empty value leaves a key out. */
export function href(path: string, query: Record<string, string | undefined> = {}): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries(query)) if (v) q.set(k, v);
  const s = q.toString();
  return s ? `${path}?${s}` : path;
}

/** The current query with some keys changed (undefined or empty removes one). */
export function withQuery(query: URLSearchParams, change: Record<string, string | undefined>): Record<string, string | undefined> {
  const out: Record<string, string | undefined> = Object.fromEntries(query.entries());
  for (const [k, v] of Object.entries(change)) out[k] = v || undefined;
  return out;
}

type LinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'href'> & { to: string };

export function Link({ to, onClick, ...rest }: LinkProps) {
  const { go } = useRoute();
  return (
    <a
      {...rest}
      href={to}
      onClick={(e) => {
        onClick?.(e);
        if (e.defaultPrevented || e.button !== 0 || e.metaKey || e.ctrlKey || e.shiftKey) return;
        e.preventDefault();
        go(to);
      }}
    />
  );
}
