import { useState, type ReactNode } from 'react';
import { Item, Picker } from '@adobe/react-spectrum';
import ChevronDown from '@spectrum-icons/workflow/ChevronDown';
import ChevronRight from '@spectrum-icons/workflow/ChevronRight';
import { bids, changes, conflicts, facts, values } from './durham';
import { Link, useRoute } from './router';
import styles from './Shell.module.css';

export type Section = 'home' | 'overview' | 'board' | 'facts' | 'conflicts' | 'values' | 'changes' | 'dev' | 'intake';

const BUILT = 'durham';

/** Whether a bid has been read at least once: the same test everywhere, from the bids list. */
export const isBuilt = (bidId: string) => (bids.find((b) => b.bid_id === bidId)?.facts ?? 0) > 0;

export function Header({ bidId }: { bidId?: string }) {
  const { go } = useRoute();
  return (
    <header className={styles.header}>
      <Link to="/" className={styles.brand}><span className={styles.mark} aria-hidden>R</span>RFP Facts</Link>
      <Picker
        aria-label="Switch bid"
        isQuiet
        selectedKey={bidId ?? null}
        placeholder="Bids"
        onSelectionChange={(k) => go(`/bids/${String(k)}`)}
      >
        {bids.map((b) => <Item key={b.bid_id}>{b.name}</Item>)}
      </Picker>
      <Link to="/library" className={styles.headLink}>Widget library</Link>
      <span className={styles.chip} title="Nothing here calls a server or a model">Mock</span>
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
      <NavLink to={`${base}/overview`} label="Overview" current={active === 'overview'} disabled={!built} />
      <NavLink to={`${base}/board`} label="Overview · widgets" count={undefined} current={active === 'board'} disabled={!built} />
      <NavLink to={`${base}/facts`} label="Facts" count={built ? facts.total : undefined} current={active === 'facts'} disabled={!built} />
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

export function BidFrame({ bidId, active, children, bare }: { bidId: string; active: Section; children: ReactNode; bare?: boolean }) {
  return (
    <div className={styles.app}>
      <Header bidId={bidId} />
      <div className={styles.body}>
        <BidNav bidId={bidId} active={active} />
        <main className={bare ? styles.mainBare : styles.main} id="main">{children}</main>
      </div>
    </div>
  );
}

export function PlainFrame({ children }: { children: ReactNode }) {
  return (
    <div className={styles.app}>
      <Header />
      <main className={styles.mainPlain} id="main">{children}</main>
    </div>
  );
}

export { BUILT };
