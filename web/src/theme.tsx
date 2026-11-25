import { useEffect, type ReactNode } from 'react';

/** The app is light only. The dark tokens in styles.css stay, unused, in case a dark theme comes back. */
export function ThemeProvider({ children }: { children: ReactNode }) {
  useEffect(() => {
    document.documentElement.dataset.theme = 'light';
  }, []);
  return <>{children}</>;
}
