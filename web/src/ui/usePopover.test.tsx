// @vitest-environment happy-dom
import { act } from 'react';
import { afterEach, describe, expect, it } from 'vitest';
import { render } from '../test/render';
import { usePopover } from './usePopover';

function Probe({ keepFocus = false }: { keepFocus?: boolean }) {
  const { open, setOpen, close, wrap, trigger, panelId, onKeyDown } = usePopover();
  return (
    <div>
      <div ref={wrap} onKeyDown={onKeyDown}>
        <button type="button" ref={trigger} aria-expanded={open} aria-controls={panelId} onClick={() => setOpen(!open)}>Open</button>
        {open && <div id={panelId} role="group" aria-label="Panel"><input type="checkbox" aria-label="Option" /><button type="button" onClick={() => close(!keepFocus)}>Pick</button></div>}
      </div>
      <button type="button">Elsewhere</button>
    </div>
  );
}

const q = (host: HTMLElement, text: string) => Array.from(host.querySelectorAll('button')).find((b) => b.textContent === text)!;
const panel = (host: HTMLElement) => host.querySelector('[role="group"]');
const fire = (target: Element, event: Event) => act(async () => { target.dispatchEvent(event); });

let mounted: { unmount: () => Promise<void> } | null = null;
afterEach(async () => { await mounted?.unmount(); mounted = null; document.body.innerHTML = ''; });

async function opened(keepFocus = false) {
  const r = await render(<Probe keepFocus={keepFocus} />);
  mounted = r;
  const trigger = q(r.host, 'Open');
  await act(async () => { trigger.focus(); trigger.click(); });
  expect(panel(r.host)).not.toBeNull();
  return { ...r, trigger };
}

describe('usePopover', () => {
  it('Escape closes the panel and puts the focus back on its button', async () => {
    const { host, trigger } = await opened();
    const box = host.querySelector('input')!;
    await act(async () => { box.focus(); });
    expect(document.activeElement).toBe(box);
    await fire(box, new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    expect(panel(host)).toBeNull();
    expect(document.activeElement).toBe(trigger);
  });

  it('a mousedown outside closes it; one inside does not', async () => {
    const { host } = await opened();
    await fire(host.querySelector('input')!, new MouseEvent('mousedown', { bubbles: true }));
    expect(panel(host)).not.toBeNull();
    await fire(q(host, 'Elsewhere'), new MouseEvent('mousedown', { bubbles: true }));
    expect(panel(host)).toBeNull();
  });

  it('focus moving outside closes it (tabbing out)', async () => {
    const { host } = await opened();
    await act(async () => { host.querySelector('input')!.focus(); });
    expect(panel(host)).not.toBeNull();
    await act(async () => { q(host, 'Elsewhere').focus(); });
    expect(panel(host)).toBeNull();
  });

  it('close(false) closes without moving the focus', async () => {
    const { host, trigger } = await opened(true);
    await act(async () => { host.querySelector('input')!.focus(); });
    await act(async () => { q(host, 'Pick').click(); });
    expect(panel(host)).toBeNull();
    expect(document.activeElement).not.toBe(trigger);
  });
});
