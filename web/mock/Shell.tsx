import { useEffect, useRef, useState, type ReactNode } from 'react';
import ChevronDown from '@spectrum-icons/workflow/ChevronDown';
import ChevronRight from '@spectrum-icons/workflow/ChevronRight';
import { bids, changes, conflicts, facts, values } from './durham';
import { allBids } from './assistant/bids';
import { Pop, Spark } from './assistant/ai';
import { Link, useRoute } from './router';
import { AssistantDock } from './assistant/AssistantDock';
import { useAssistant } from './assistant/AssistantContext';
import styles from './Shell.module.css';

export type Section = 'home' | 'overview' | 'board' | 'facts' | 'conflicts' | 'values' | 'changes' | 'dev' | 'intake' | 'planned' | 'matrix' | 'outline';

const BUILT = 'durham';

/** Whether a bid has been read at least once: the same test everywhere, from the bids list. */
export const isBuilt = (bidId: string) => (bids.find((b) => b.bid_id === bidId)?.facts ?? 0) > 0;

const Chevron = () => <svg width="10" height="10" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M3 6l5 5 5-5" /></svg>;

export type Tab = 'home' | 'bids' | 'library';

function Tabs({ tab }: { tab?: Tab }) {
  return (
    <nav className={styles.tabs} aria-label="Sections">
      <Link to="/" className={styles.tab} aria-current={tab === 'home' ? 'page' : undefined}>Home</Link>
      <Link to="/bids" className={styles.tab} aria-current={tab === 'bids' ? 'page' : undefined}>Bids<span className={styles.tabCount}>{allBids.length}</span></Link>
      <Link to="/library" className={styles.tab} aria-current={tab === 'library' ? 'page' : undefined}>Widget library</Link>
    </nav>
  );
}

/** The top bar: the brand, then the sections (Home, Bids, Widget library); inside a bid, the breadcrumb "Bids / Durham" instead. */
export function Header({ bidId, tab }: { bidId?: string; tab?: Tab }) {
  const { go } = useRoute();
  const { open, setOpen, setPaletteOpen } = useAssistant();
  const bid = allBids.find((b) => b.bid_id === bidId);
  return (
    <header className={styles.header}>
      <Link to="/" className={styles.brand}><span className={styles.mark} aria-hidden><Spark size={14} white /></span>RFP Facts</Link>
      {bidId ? (
        <nav className={styles.trail} aria-label="Breadcrumb">
          <Link to="/bids" className={styles.crumbLink}>Bids</Link>
          <span className={styles.crumb} aria-hidden>/</span>
          <Pop label="Switch bid" trigger={({ toggle }) => (
            <button type="button" className={styles.switch} aria-label="Switch bid" onClick={toggle}>{bid?.name ?? 'Bid'}<Chevron /></button>
          )}>
            {(close) => (
              <div className={styles.bidList}>
                <button type="button" onClick={() => { close(); go('/bids'); }}>All bids<small>{allBids.length} bids</small></button>
                {allBids.filter((b) => !b.mock).map((b) => <button key={b.bid_id} type="button" onClick={() => { close(); go(`/bids/${b.bid_id}`); }}>{b.name}<small>{b.customer || 'No customer set'}</small></button>)}
              </div>
            )}
          </Pop>
        </nav>
      ) : <Tabs tab={tab} />}
      <div className={styles.right}>
        {bidId && <Link to="/library" className={styles.headLink}>Widget library</Link>}
        {tab === 'home'
          ? <button type="button" className={styles.headLink} style={{ border: 0, background: 'none', cursor: 'pointer' }} onClick={() => setPaletteOpen(true)} aria-label="Open the command box">Search or ask <span className={styles.kbd}>Ctrl K</span></button>
          : <button type="button" className={styles.ask} aria-pressed={open} aria-label={open ? 'Close the assistant' : 'Open the assistant'} onClick={() => setOpen(!open)}><Spark size={14} />Ask<kbd>Ctrl K</kbd></button>}
        <span className={styles.chip} title="Nothing here calls a server or a model">Mock</span>
      </div>
    </header>
  );
}

function NavLink({ to, label, count, current, disabled }: { to: string; label: string; count?: number; current: boolean; disabled?: boolean }) {
  if (disabled) return <span className={styles.item} aria-disabled="true">{label}</span>;
  return (
    <Link to={to} className={styles.item} aria-current={current ? 'page' : undefined}>
      {label}
      {count !== undefined && <span className={styles.count}>{count}</span>}
    </Link>
  );
}

export function BidNav({ bidId, active }: { bidId: string; active: Section }) {
  const built = isBuilt(bidId);
  const [dev, setDev] = useState(active === 'dev');
  const base = `/bids/${bidId}`;
  const open = conflicts.filter((c) => c.status === 'open').length;
  const bid = bids.find((b) => b.bid_id === bidId);
  return (
    <nav className={styles.nav} aria-label="This bid">
      <div className={styles.bidName}>{bid?.name}<div className={styles.bidSub}>{bid?.customer || 'No customer set'}</div></div>
      {!built && <NavLink to={`${base}`} label="Bid home" current={active === 'home'} />}
      {!built && <NavLink to={`${base}/intake`} label="Documents" current={active === 'intake'} />}
      <NavLink to={`${base}/planned`} label="Overview" current={active === 'planned'} disabled={!built} />
      <NavLink to={`${base}/overview`} label="Standard overview" current={active === 'overview'} disabled={!built} />
      <NavLink to={`${base}/board`} label="Widgets board" count={undefined} current={active === 'board'} disabled={!built} />
      <div className={styles.rule} />
      <NavLink to={`${base}/facts`} label="Facts" count={built ? facts.total : undefined} current={active === 'facts'} disabled={!built} />
      <NavLink to={`${base}/matrix`} label="Compliance matrix" current={active === 'matrix'} disabled={!built} />
      <NavLink to={`${base}/outline`} label="Response outline" current={active === 'outline'} disabled={!built} />
      <NavLink to={`${base}/conflicts`} label="Conflicts" count={built ? open : undefined} current={active === 'conflicts'} disabled={!built} />
      <NavLink to={`${base}/values`} label="Values" count={built ? values.length : undefined} current={active === 'values'} disabled={!built} />
      <NavLink to={`${base}/changes`} label="Changes" count={built ? changes.length : undefined} current={active === 'changes'} disabled={!built} />
      {built && <NavLink to={`${base}/intake`} label="Documents" current={active === 'intake'} />}
      {!built && <p className={styles.hint}>Overview, facts and conflicts appear after the first read.</p>}
      {built && (
        <div className={styles.dev}>
          <a href="#developer" className={styles.devToggle} aria-expanded={dev} onClick={(e) => { e.preventDefault(); setDev(!dev); }}>
            {dev ? <ChevronDown size="XS" /> : <ChevronRight size="XS" />}Developer
          </a>
          {dev && (
            <div className={styles.sub}>
              <NavLink to={`${base}/dev?tab=report`} label="Run report" current={active === 'dev'} />
              <NavLink to={`${base}/dev?tab=costs`} label="Costs" current={false} />
              <NavLink to={`${base}/dev?tab=chat`} label="Chat log" current={false} />
            </div>
          )}
        </div>
      )}
    </nav>
  );
}

/** A slim rail instead of the bid navigation, for pages that need the width: a button opens the full navigation over the page. */
function BidRail({ bidId, active }: { bidId: string; active: Section }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const down = (e: MouseEvent) => { if (!ref.current?.contains(e.target as Node)) setOpen(false); };
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false); };
    document.addEventListener('mousedown', down);
    document.addEventListener('keydown', key);
    return () => { document.removeEventListener('mousedown', down); document.removeEventListener('keydown', key); };
  }, [open]);
  return (
    <div className={styles.rail} ref={ref}>
      <button type="button" className={styles.railBtn} aria-expanded={open} aria-label="Bid menu" title="Bid menu" onClick={() => setOpen(!open)}>
        <svg width="18" height="18" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" aria-hidden><path d="M2.5 4h11M2.5 8h11M2.5 12h11" /></svg>
      </button>
      {open && <div className={styles.railPanel}><BidNav bidId={bidId} active={active} /></div>}
    </div>
  );
}

export function BidFrame({ bidId, active, children, bare, wide }: { bidId: string; active: Section; children: ReactNode; bare?: boolean; wide?: boolean }) {
  const { open } = useAssistant();
  return (
    <div className={styles.app}>
      <Header bidId={bidId} />
      <div className={styles.below}>
        <div className={wide ? styles.bodyWide : styles.body}>
          {wide ? <BidRail bidId={bidId} active={active} /> : <BidNav bidId={bidId} active={active} />}
          <main className={bare ? styles.mainBare : styles.main} id="main">{children}</main>
        </div>
        {open && <AssistantDock />}
      </div>
    </div>
  );
}

/** The home page: no left navigation, the assistant is the page. */
export function HomeFrame({ children }: { children: ReactNode }) {
  return (
    <div className={styles.app}>
      <Header tab="home" />
      <main className={styles.mainHome} id="main">{children}</main>
    </div>
  );
}

/** A page with no left navigation but the assistant dock: the Bids list and the widget library. */
export function PlainFrame({ children, tab }: { children: ReactNode; tab: Tab }) {
  const { open } = useAssistant();
  return (
    <div className={styles.app}>
      <Header tab={tab} />
      <div className={styles.below}>
        <main className={styles.mainPlain} id="main">{children}</main>
        {open && <AssistantDock />}
      </div>
    </div>
  );
}

export { BUILT };
