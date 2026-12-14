import { ActionButton, Item, Picker, Text } from '@adobe/react-spectrum';
import Chat from '@spectrum-icons/workflow/Chat';
import { Link, NavLink, useNavigate, useSearchParams } from 'react-router';
import { useBids } from '../api/queries';
import { useRules } from '../api/companyQueries';
import { NO_ROLE, useActingAs } from './useActingAs';
import styles from './Shell.module.css';

/** The role the person says they act as (no sign-in in this concept), picked from the roles the company rules use. */
function ActingAs() {
  const rules = useRules();
  const [role, setRole] = useActingAs();
  const roles = rules.data?.approvers ?? [];
  return (
    <div className={styles.actingAs} title="No sign-in in this concept: you say who you are.">
      <Picker
        label="Acting as"
        labelPosition="side"
        isQuiet
        selectedKey={role ?? NO_ROLE}
        onSelectionChange={(k) => setRole(k === NO_ROLE ? null : String(k))}
      >
        {[<Item key={NO_ROLE}>No role</Item>, ...roles.map((a) => <Item key={a.role}>{a.role}</Item>)]}
      </Picker>
    </div>
  );
}

/** Outside a bid: Home, Bids and Company rules. Inside one: a way back to the list and the one bid switcher. The assistant button is on every page. */
export function Header({ bidId }: { bidId?: string }) {
  const navigate = useNavigate();
  const bids = useBids();
  const [params, setParams] = useSearchParams();
  const chatOpen = params.get('chat') === '1';
  const toggleChat = () => setParams((p) => { const next = new URLSearchParams(p); if (chatOpen) next.delete('chat'); else next.set('chat', '1'); return next; });
  return (
    <header className={styles.header}>
      <Link to="/" className={styles.brand}><span className={styles.mark} aria-hidden>R</span>RFP Facts</Link>
      {bidId ? (
        <nav className={styles.trail} aria-label="Breadcrumb">
          <Link to="/bids" className={styles.crumbLink}>Bids</Link>
          <span className={styles.crumb} aria-hidden>/</span>
          <Picker
            aria-label="Switch bid"
            isQuiet
            selectedKey={bidId}
            placeholder="Bids"
            items={bids.data ?? []}
            onSelectionChange={(k) => navigate(`/bids/${String(k)}`)}
          >
            {(b) => <Item key={b.bid_id}>{b.name}</Item>}
          </Picker>
        </nav>
      ) : (
        <nav className={styles.tabs} aria-label="Sections">
          <NavLink to="/" end className={styles.tab}>Home</NavLink>
          <NavLink to="/bids" className={styles.tab}>Bids{bids.data && <span className={styles.tabCount}>{bids.data.length}</span>}</NavLink>
          <NavLink to="/company-rules" className={styles.tab}>Company rules</NavLink>
        </nav>
      )}
      <ActingAs />
      <ActionButton UNSAFE_className={styles.assistant} isQuiet={!chatOpen} onPress={toggleChat} aria-pressed={chatOpen}>
        <Chat /><Text>{chatOpen ? 'Hide assistant' : 'Assistant'}</Text>
      </ActionButton>
    </header>
  );
}
