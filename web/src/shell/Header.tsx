import { ActionButton, Item, Picker, Text } from '@adobe/react-spectrum';
import Chat from '@spectrum-icons/workflow/Chat';
import { Link, NavLink, useNavigate, useSearchParams } from 'react-router';
import { useBids } from '../api/queries';
import styles from './Shell.module.css';

/** Outside a bid: Home and Bids. Inside one: a way back to the list and the one bid switcher. The assistant button is on every page. */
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
        </nav>
      )}
      <ActionButton UNSAFE_className={styles.assistant} isQuiet={!chatOpen} onPress={toggleChat} aria-pressed={chatOpen}>
        <Chat /><Text>{chatOpen ? 'Hide assistant' : 'Assistant'}</Text>
      </ActionButton>
    </header>
  );
}
