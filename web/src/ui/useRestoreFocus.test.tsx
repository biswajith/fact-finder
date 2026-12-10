// @vitest-environment happy-dom
import { afterEach, describe, expect, it } from 'vitest';
import { act } from 'react';
import { render } from '../test/render';
import { useRestoreFocus } from './useRestoreFocus';

function Probe({ open }: { open: boolean }) {
  useRestoreFocus(open);
  return null;
}

let mounted: { unmount: () => Promise<void> } | null = null;
afterEach(async () => { await mounted?.unmount(); mounted = null; document.body.innerHTML = ''; });

describe('useRestoreFocus', () => {
  it('closing gives the focus back to what had it when it opened', async () => {
    const opener = document.body.appendChild(document.createElement('button'));
    const other = document.body.appendChild(document.createElement('button'));
    opener.focus();
    const r = await render(<Probe open={false} />);
    mounted = r;
    await r.update(<Probe open />);
    other.focus();
    expect(document.activeElement).toBe(other);
    await r.update(<Probe open={false} />);
    expect(document.activeElement).toBe(opener);
  });

  it('an opener that left the page is not focused', async () => {
    const opener = document.body.appendChild(document.createElement('button'));
    const other = document.body.appendChild(document.createElement('button'));
    opener.focus();
    const r = await render(<Probe open={false} />);
    mounted = r;
    await r.update(<Probe open />);
    other.focus();
    await act(async () => { opener.remove(); });
    await r.update(<Probe open={false} />);
    expect(document.activeElement).toBe(other);
  });
});
