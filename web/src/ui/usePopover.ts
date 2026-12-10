import { useEffect, useId, useState, type KeyboardEvent } from 'react';

/** A button that opens a panel beside it: the panel closes on a mousedown or focus outside, and Escape closes it and puts the focus
 *  back on the button. `close(false)` closes without moving the focus (after a pick that focuses something else). Take the values apart (`const { wrap, ... } = usePopover()`): the lint rule on refs
 *  reads `p.x` as a ref access once `p.wrap` is passed to a `ref` prop. */
export function usePopover() {
  const [open, setOpen] = useState(false);
  // The elements are kept in state and passed on as callback refs, so a component never reads a ref during render.
  const [wrap, setWrap] = useState<HTMLElement | null>(null);
  const [trigger, setTrigger] = useState<HTMLElement | null>(null);
  const panelId = useId();
  useEffect(() => {
    if (!open) return;
    const outside = (e: Event) => { if (!(e.target instanceof Node) || !wrap?.contains(e.target)) setOpen(false); };
    document.addEventListener('mousedown', outside);
    document.addEventListener('focusin', outside);
    return () => { document.removeEventListener('mousedown', outside); document.removeEventListener('focusin', outside); };
  }, [open, wrap]);
  const close = (refocus = true) => { setOpen(false); if (refocus) trigger?.focus(); };
  const onKeyDown = (e: KeyboardEvent) => { if (e.key === 'Escape' && open) { e.stopPropagation(); close(); } };
  return { open, setOpen, close, wrap: setWrap, trigger: setTrigger, panelId, onKeyDown };
}
