import { useEffect, useRef } from 'react';

/** While `open`, remembers what had the focus when it opened, and gives the focus back to it when it closes (if it is still on the page). */
export function useRestoreFocus(open: boolean): void {
  const before = useRef<HTMLElement | null>(null);
  useEffect(() => {
    if (!open) return;
    before.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    return () => { if (before.current?.isConnected) before.current.focus(); };
  }, [open]);
}
