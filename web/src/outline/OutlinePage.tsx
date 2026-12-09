// The bid's latest response outline in full (DECISIONS: slice 3, 14): the outline's nav on the left, the selected view on the right, each
// pane scrolling on its own. Change it in words, see the customer's instructions and withdraw one, answer its open questions, and read
// every part as a brief. Every change is a chat message in the bid's one chat turn, shown in the docked chat and, while it runs, live on
// the page; nothing here changes the outline itself. The page draws from a LiveState (lib/outlineLive.ts): the stored outline with each
// part's state in a run.
import { useCallback, useEffect, useMemo, useRef, useState, type ComponentType } from 'react';
import { AlertDialog, Button, Content, DialogContainer, Heading, InlineAlert, ProgressCircle } from '@adobe/react-spectrum';
import { useSearchParams } from 'react-router';
import { outlineFileUrl } from '../api/chatQueries';
import { useClearOutline, useLatestOutline } from '../api/outlineQueries';
import { useChatDraft } from '../chat/ChatStreamContext';
import type { OutlinePage as Stored } from '../api/types';
import type { LiveState } from '../lib/outlineLive';
import { MAKE_MESSAGE, cleanTitle, factIdsByLabel, conflictLabels, indexItems, needsOf, partNumbers, onView, viewFromParams, viewOfPlace, viewParams, type View } from '../lib/outlinePageView';
import { subId } from '../lib/outlineSubs';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { AllItems } from './AllItems';
import { PartBrief } from './Brief';
import { type OutlineChat, useOutlineChat } from './ChangeBox';
import { OCtx, useO, type Ctl } from './ctx';
import { DraftingView, titleOf } from './DraftingView';
import { Drawer } from './Drawer';
import { FixedView, repairCounts } from './Fixed';
import { Instructions } from './Instructions';
import { LabelFacts } from './Labels';
import { LeftView, SendingView, WholeView } from './Lists';
import { Needs } from './Needs';
import { Summary } from './Summary';
import { Tree } from './Tree';
import { useLiveOutline, type Run } from './useLiveOutline';
import styles from './outline.module.css';

export function OutlinePage() {
  const bid = useCurrentBid().bid_id;
  const outline = useLatestOutline(bid);
  const chat = useOutlineChat();
  if (outline.isPending) return <div className={page.center}><ProgressCircle isIndeterminate aria-label="Loading the outline" /></div>;
  if (outline.isError) return <div className={page.page}><PageHead title="Response outline" /><InlineError title="The outline could not be loaded" error={outline.error} /></div>;
  // With no outline yet, the page stays the empty one until the turn that makes it starts; then it fills in live, in the same two panes.
  if (!outline.data && !chat.pending) return <NoOutline chat={chat} />;
  return <Shown bid={bid} stored={outline.data ?? null} chat={chat} />;
}

function NoOutline({ chat }: { chat: OutlineChat }) {
  return (
    <div className={page.page}>
      <PageHead title="Response outline" />
      <div className={page.empty}>
        <p>No outline has been made for this bid yet.</p>
        <Button variant="accent" isDisabled={chat.noKey || chat.sending} onPress={() => chat.say(MAKE_MESSAGE)}>Make the outline</Button>
      </div>
      {chat.error && <div role="alert"><InlineError title="The assistant could not answer" error={chat.error} /></div>}
    </div>
  );
}

const sameView = (a: View, b: View): boolean => JSON.stringify(viewParams(a)) === JSON.stringify(viewParams(b));

/** The view the URL names; none (or one the outline lacks) opens what needs the user, and with nothing to handle the summary. While a
 *  run goes the view that tells it is the one that opens, and it exists only then; the record of what was fixed exists only when there
 *  is one. It is written into the URL, so a link and Back come back to it. */
function useView(o: LiveState, run: Run | null): { view: View; go: (v: View) => void } {
  const [params, setParams] = useSearchParams();
  const open = needsOf(o).total + (run?.asking.length ?? 0) > 0;
  const running = run !== null;
  const fallback = useMemo<View>(() => (running ? { t: 'drafting' } : open ? { t: 'needs' } : { t: 'summary' }), [running, open]);
  const found = viewFromParams(params.get('view'), params.get('tab'), o.parts.map((p) => p.key));
  const recorded = repairCounts(o.repair.findings);
  const exists = found?.t === 'drafting' ? running : found?.t === 'fixed' ? !running && recorded.fixed + recorded.forYou > 0 : true;
  const named = exists ? found : null;
  // The address as it is now, not as this render saw it: the chat opens in the same moment a run starts, and one write must keep the other's.
  const write = useCallback((v: View, replace: boolean) => setParams(() => {
    const next = new URLSearchParams(window.location.search);
    const { view, tab } = viewParams(v);
    next.set('view', view);
    if (tab) next.set('tab', tab); else next.delete('tab');
    return next;
  }, { replace }), [setParams]);
  useEffect(() => { if (!named) write(fallback, true); }, [named, fallback, write]);
  return { view: named ?? fallback, go: (v) => { if (!onView(window.location.search, v)) write(v, false); } };
}

/** What the page remembers between views: the open item, the row that flashes, the box's prefill, and where Brief goes back to. */
function useBrowse(view: View, go: (v: View) => void) {
  const [item, setItem] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [subFlash, setSubFlash] = useState<{ id: string; n: number } | null>(null);
  const [q, setQ] = useState('');
  const [prefill, setPrefill] = useState({ text: '', nonce: 0 });
  const [brief, setBrief] = useState<View>(view.t === 'all' ? { t: 'needs' } : view);
  if (view.t !== 'all' && !sameView(view, brief)) setBrief(view);
  const key = JSON.stringify(viewParams(view));
  useEffect(() => {
    if (!flash) return;
    const t = window.setTimeout(() => document.querySelector(`[data-item="${CSS.escape(flash)}"]`)?.scrollIntoView({ block: 'center', behavior: 'smooth' }), 60);
    const off = window.setTimeout(() => setFlash(null), 2400);
    return () => { window.clearTimeout(t); window.clearTimeout(off); };
  }, [flash, key]);
  // A sub-section jump: the same scroll and flash, to the sub-section's group on the part's page. When the jump also
  // opens the part, the group is drawn a little later, so look for it until it is there.
  useEffect(() => {
    if (!subFlash) return;
    let tries = 0;
    const find = () => {
      const el = document.getElementById(subFlash.id);
      if (el) el.scrollIntoView({ block: 'start', behavior: 'smooth' });
      else if (tries++ < 25) t = window.setTimeout(find, 60);
    };
    let t = window.setTimeout(find, 60);
    const off = window.setTimeout(() => setSubFlash(null), 2400);
    return () => { window.clearTimeout(t); window.clearTimeout(off); };
  }, [subFlash, key]);
  const goTo = (v: View) => { go(v); setItem(null); setFlash(null); setSubFlash(null); };
  return { item, setItem, flash, setFlash, subFlash, setSubFlash, q, setQ, prefill, setPrefill, brief, goTo, key };
}

function Shown({ bid, stored, chat }: { bid: string; stored: Stored | null; chat: OutlineChat }) {
  const { o, run } = useLiveOutline(stored, chat.pending);
  const { view, go } = useView(o, run);
  const b = useBrowse(view, go);
  // A run that starts takes the page to the view that tells it; the parts stay open to read from the nav.
  const going = run !== null;
  const wasGoing = useRef(false);
  useEffect(() => { if (going && !wasGoing.current) go({ t: 'drafting' }); wasGoing.current = going; }, [going, go]);
  const draft = useChatDraft();
  const index = useMemo(() => indexItems(o), [o]);
  const ctl: Ctl = {
    bid, o, index, numbers: partNumbers(o.parts), conflicted: conflictLabels(o.conflicts), view, brief: b.brief, go: b.goTo,
    q: b.q, setQ: b.setQ, item: b.item, openItem: b.setItem,
    goPlace: (key, label) => { b.goTo(viewOfPlace(key, o)); b.setFlash(label ?? null); },
    flash: b.flash,
    goSub: (key, i) => { b.goTo({ t: 'part', key }); b.setSubFlash((f) => ({ id: subId(key, i), n: (f?.n ?? 0) + 1 })); },
    subFlash: b.subFlash,
    askAbout: (label) => { draft.set(`Where is ${label} answered in the response outline, and what should the response say?`); chat.openDock(); b.setItem(null); },
    chat, run, blocked: o.editable, composer: b.prefill,
    openComposer: (text) => { b.goTo({ t: 'instr' }); b.setPrefill((p) => ({ text, nonce: p.nonce + 1 })); },
  };
  const part = view.t === 'part' ? o.parts.find((p) => p.key === view.key) : undefined;
  return (
    <OCtx.Provider value={ctl}>
      <LabelFacts bid={bid} ids={factIdsByLabel(o)}>
        <div className={styles.page}>
          <Tree />
          <section className={styles.pane} aria-label="Content">
            <PaneHead prefill={part ? `In ${cleanTitle(part.title)}: ` : ''} />
            {o.stale && (
              <div className={styles.stale}>
                <InlineAlert variant="notice">
                  <Heading>The bid has changed since this outline was made.</Heading>
                  <Content>Make it again from the chat; your instructions are applied again.</Content>
                </InlineAlert>
              </div>
            )}
            <div className={styles.scroll} key={b.key}>
              <div className={view.t === 'all' ? styles.wide : styles.col}>
                {!run && chat.error && <div role="alert"><InlineError title="The assistant could not answer" error={chat.error} /></div>}
                <Centre />
              </div>
            </div>
            <Drawer />
          </section>
        </div>
      </LabelFacts>
    </OCtx.Provider>
  );
}

const VIEWS: Record<Exclude<View['t'], 'part' | 'left'>, ComponentType> = {
  needs: Needs, summary: Summary, instr: Instructions, all: AllItems, whole: WholeView, sending: SendingView, drafting: Drafting, fixed: FixedView,
};

/** The view the nav has selected, drawn in the right pane. */
function Centre() {
  const { view, o } = useO();
  if (view.t === 'left') return <LeftView tab={view.tab} />;
  if (view.t === 'part') { const p = o.parts.find((x) => x.key === view.key); return p ? <PartBrief key={p.key} part={p} /> : null; }
  const V = VIEWS[view.t];
  return <V />;
}

/** The running turn, told: its title is what the outline tool is doing, "Changing the outline" until it says. */
function Drafting() {
  const { bid, run } = useO();
  return run ? <DraftingView run={run} bid={bid} title={titleOf(run.pending, 'Changing the outline')} /> : null;
}

/** The buttons above the view: change in words, download the outline, and clear it. */
function PaneHead({ prefill }: { prefill: string }) {
  const { bid, o, chat, blocked, openComposer } = useO();
  return (
    <div className={styles.paneHead}>
      <span className={styles.grow} />
      <button type="button" className={styles.btn} disabled={blocked !== '' || chat.noKey || chat.sending} onClick={() => openComposer(prefill)}>Change in words</button>
      {o.id && <a className={styles.btn} href={outlineFileUrl(bid, o.id)} download>Download</a>}
      <ClearButton bid={bid} sending={chat.sending} />
    </div>
  );
}

/** Clears the bid's outlines after a yes, so the outline can be made again; the facts and the chat stay. */
function ClearButton({ bid, sending }: { bid: string; sending: boolean }) {
  const [asking, setAsking] = useState(false);
  const clear = useClearOutline(bid);
  return (
    <>
      <Button variant="secondary" isQuiet isDisabled={sending || clear.isPending} onPress={() => setAsking(true)}>Clear the outline</Button>
      {clear.isError && <InlineError title="The outline could not be cleared" error={clear.error} />}
      <DialogContainer onDismiss={() => setAsking(false)}>
        {asking && (
          <AlertDialog title="Clear the outline?" variant="destructive" primaryActionLabel="Clear" cancelLabel="Cancel" onPrimaryAction={() => clear.mutate()}>
            The outline, its answers and your instructions for it will be removed. The facts and the chat are not touched.
          </AlertDialog>
        )}
      </DialogContainer>
    </>
  );
}
