import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { ActionButton, Button, Content, Dialog, DialogContainer, DialogTrigger, Heading, Item, Picker, Text } from '@adobe/react-spectrum';
import Add from '@spectrum-icons/workflow/Add';
import Chat from '@spectrum-icons/workflow/Chat';
import MagicWand from '@spectrum-icons/workflow/MagicWand';
import Visibility from '@spectrum-icons/workflow/Visibility';
import { Link, href, useRoute, withQuery } from '../router';
import page from '../ui/Page.module.css';
import { PageHead } from '../ui/PageHead';
import { AddDialog, EditDialog, SaveDialog } from '../widgets/DefineDialog';
import { PROFILES, select, type Card } from '../widgets/model';
import { useWidgets } from '../widgets/store';
import { WidgetCard } from '../widgets/WidgetCard';
import { WidgetChat } from '../widgets/WidgetChat';
import styles from './WidgetsPage.module.css';

type Open = { kind: 'add' } | { kind: 'edit'; id: string } | { kind: 'save'; id: string } | null;

/** The Overview, every card a widget (docs/overview-widgets-proposal.md). */
export function WidgetsPage() {
  const w = useWidgets();
  const { query, go } = useRoute();
  const chatOpen = query.get('chat') !== '0';
  const [open, setOpen] = useState<Open>(null);
  const [flash, setFlash] = useState('');
  const profile = PROFILES.find((p) => p.key === w.s.profile)!;

  const focus = (id: string) => {
    document.getElementById(`w-${id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    setFlash(id);
  };
  useEffect(() => { if (!flash) return; const t = window.setTimeout(() => setFlash(''), 1800); return () => clearTimeout(t); }, [flash]);

  const insurance = w.s.library.find((d) => d.id === 'lib_insurance');
  const suggest = insurance && !w.shown(insurance.id) && !w.shown('chat_insurance') && !w.s.dismissed.includes(insurance.id) ? insurance : undefined;
  const hidden = w.s.layout.hidden.map((id) => w.def(id)).filter((d) => !!d);
  const cards = w.s.layout.cards.filter((c) => w.def(c.id));
  const setChat = (on: boolean) => go(href('/bids/durham/board', withQuery(query, { chat: on ? undefined : '0' })), { replace: true });

  return (
    <div className={styles.stage}>
      <div className={styles.scroll}>
        <div className={`${page.page} ${styles.inner}`}>
          <PageHead
            title="Overview"
            sub={<>Every card is a widget written from the facts. <Link to="/library" className={styles.inline}>Widget library</Link></>}
          >
            <Picker aria-label="Profile" label="Laid out for" labelPosition="side" selectedKey={w.s.profile} onSelectionChange={(k) => w.setProfile(String(k))} width="size-2400">
              {PROFILES.map((p) => <Item key={p.key} textValue={p.label}><Text>{p.label}</Text><Text slot="description">{p.about}</Text></Item>)}
            </Picker>
            {hidden.length > 0 && (
              <DialogTrigger type="popover" placement="bottom end">
                <ActionButton><Visibility /><Text>Hidden ({hidden.length})</Text></ActionButton>
                {(close) => (
                  <Dialog width="size-3600">
                    <Heading>Hidden widgets</Heading>
                    <Content>
                      <ul className={styles.hiddenList}>
                        {hidden.map((d) => <li key={d.id}><span>{d.title}</span><Button variant="secondary" style="outline" onPress={() => { w.add(d.id); close(); window.setTimeout(() => focus(d.id), 60); }}>Show</Button></li>)}
                      </ul>
                    </Content>
                  </Dialog>
                )}
              </DialogTrigger>
            )}
            <Button variant="accent" onPress={() => setOpen({ kind: 'add' })}><Add /><Text>Add widget</Text></Button>
            {!chatOpen && <ActionButton onPress={() => setChat(true)}><Chat /><Text>Ask</Text></ActionButton>}
          </PageHead>

          {w.s.customized && (
            <div className={styles.customized}>
              Changed from the {profile.label} layout.
              <button type="button" className={styles.link} onClick={() => w.setProfile(profile.key)}>Reset to it</button>
            </div>
          )}

          {suggest && (
            <div className={styles.suggest} role="note">
              <MagicWand size="S" />
              <div className={styles.suggestText}>
                <strong>Suggested for this bid: {suggest.title}.</strong> Durham has {select(suggest.scope).length} insurance facts, one of them not final. It is in the library.
              </div>
              <Button variant="secondary" onPress={() => { w.add(suggest.id); window.setTimeout(() => focus(suggest.id), 60); }}>Add it</Button>
              <ActionButton isQuiet onPress={() => w.dismiss(suggest.id)}>Not now</ActionButton>
            </div>
          )}

          <Board cards={cards} render={(c, i) => (
            <WidgetCard key={c.id} d={w.def(c.id)!} width={c.width} first={i === 0} last={i === cards.length - 1} flash={flash === c.id}
              onEdit={(id) => setOpen({ kind: 'edit', id })} onSave={(id) => setOpen({ kind: 'save', id })} />
          )} />
          {cards.length === 0 && <div className={page.empty}>Every widget is hidden. Add one, or reset to the {profile.label} layout.</div>}

          <div className={styles.mockFoot}>
            Mock: nothing calls a model. Widget content is written out in advance; one you describe is filled with the facts it selects.
            <button type="button" className={styles.link} onClick={() => { w.reset(); sessionStorage.removeItem('widgets-mock-chat-v1'); window.location.reload(); }}>Start the widget mock over</button>
          </div>
        </div>
      </div>
      {chatOpen && <WidgetChat onClose={() => setChat(false)} onFocus={focus} />}

      <DialogContainer onDismiss={() => setOpen(null)}>
        {open?.kind === 'add' && <AddDialog close={() => setOpen(null)} onAdded={(id) => window.setTimeout(() => focus(id), 80)} />}
        {open?.kind === 'edit' && <EditDialog id={open.id} close={() => setOpen(null)} onCopied={(id) => window.setTimeout(() => focus(id), 80)} />}
        {open?.kind === 'save' && <SaveDialog id={open.id} close={() => setOpen(null)} />}
      </DialogContainer>
    </div>
  );
}

/** Half-width cards stack in two columns, each card going under the shorter column, so a short card beside a long one
 *  leaves no gap. A full-width card ends the run and spans both. Heights are measured as the cards render. */
function Board({ cards, render }: { cards: Card[]; render: (c: Card, i: number) => ReactNode }) {
  const [heights, setHeights] = useState<Record<string, number>>({});
  const root = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const el = root.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const next: Record<string, number> = {};
      el.querySelectorAll<HTMLElement>('[data-card]').forEach((n) => { next[n.dataset.card!] = Math.round(n.getBoundingClientRect().height); });
      setHeights((prev) => (Object.keys(next).some((k) => prev[k] !== next[k]) ? next : prev));
    });
    el.querySelectorAll('[data-card]').forEach((n) => ro.observe(n));
    return () => ro.disconnect();
  });
  const runs: (Card | Card[])[] = [];
  for (const c of cards) {
    const last = runs[runs.length - 1];
    if (c.width === 'full') runs.push(c);
    else if (Array.isArray(last)) last.push(c);
    else runs.push([c]);
  }
  const at = (c: Card) => cards.indexOf(c);
  const wrap = (c: Card) => <div key={c.id} data-card={c.id} className={styles.slot}>{render(c, at(c))}</div>;
  return (
    <div ref={root} className={styles.board}>
      {runs.map((r) => {
        if (!Array.isArray(r)) return wrap(r);
        const cols: [Card[], Card[]] = [[], []];
        const sum = [0, 0];
        for (const c of r) {
          const k = sum[0] <= sum[1] ? 0 : 1;
          cols[k].push(c);
          sum[k] += (heights[c.id] ?? 400) + 16;
        }
        return (
          <div key={r[0].id} className={styles.run}>
            {cols.map((col, k) => <div key={k} className={styles.col}>{col.map(wrap)}</div>)}
          </div>
        );
      })}
    </div>
  );
}
