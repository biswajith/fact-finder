import { ActionButton, Item, Picker, Text } from '@adobe/react-spectrum';
import Chat from '@spectrum-icons/workflow/Chat';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { useBids } from '../api/queries';
import styles from './Shell.module.css';

/** The brand, the one bid switcher and, inside a bid, the button that opens or closes the assistant (`?chat=1`; the bid frame keeps it open across pages). */
export function Header({ bidId }: { bidId?: string }) {
  const navigate = useNavigate();
  const bids = useBids();
  const [params, setParams] = useSearchParams();
  const chatOpen = params.get('chat') === '1';
  const toggleChat = () => setParams((p) => { const next = new URLSearchParams(p); if (chatOpen) next.delete('chat'); else next.set('chat', '1'); return next; });
  return (
    <header className={styles.header}>
      <Link to="/" className={styles.brand}><span className={styles.mark} aria-hidden>R</span>RFP Facts</Link>
      <Picker
        aria-label="Switch bid"
        isQuiet
        selectedKey={bidId ?? null}
        placeholder="Bids"
        items={bids.data ?? []}
        onSelectionChange={(k) => navigate(`/bids/${String(k)}`)}
      >
        {(b) => <Item key={b.bid_id}>{b.name}</Item>}
      </Picker>
      {bidId && (
        <ActionButton UNSAFE_className={styles.assistant} isQuiet={!chatOpen} onPress={toggleChat} aria-pressed={chatOpen}>
          <Chat /><Text>{chatOpen ? 'Hide assistant' : 'Assistant'}</Text>
        </ActionButton>
      )}
    </header>
  );
}
