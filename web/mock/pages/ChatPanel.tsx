import { useState, type ReactNode } from 'react';
import { ActionButton, Button, TextField, ToastQueue } from '@adobe/react-spectrum';
import Close from '@spectrum-icons/workflow/Close';
import { splitFactTokens } from '../../src/lib/factTokens';
import { chat, type ChatMessage } from '../durham';
import { Link } from '../router';
import styles from './ChatPanel.module.css';

interface Props {
  /** `drawer` slides over the page; `docked` sits beside it. */
  mode: 'drawer' | 'docked';
  onClose: () => void;
  hrefFor: (factId: string) => string;
  /** A fact the customer asked about from its detail: the box starts with a question about it. */
  about?: string;
}

function Text({ text, hrefFor }: { text: string; hrefFor: (id: string) => string }): ReactNode {
  return splitFactTokens(text).map((seg, i) =>
    seg.kind === 'text' ? <span key={i}>{seg.text}</span> : <Link key={i} to={hrefFor(seg.factId)} className={styles.fact}>fact</Link>);
}

function PlanCard({ m, hrefFor }: { m: ChatMessage; hrefFor: (id: string) => string }) {
  const [answer, setAnswer] = useState<'' | 'yes' | 'no'>('');
  const p = m.planning;
  if (!p?.steps?.length) return null;
  const waiting = p.status === 'awaiting_approval' && !answer;
  return (
    <div className={styles.plan}>
      <div className={styles.planTitle}>Plan</div>
      <ol className={styles.steps}>
        {p.steps.map((s, i) => (
          <li key={i} className={s.done ? styles.done : ''}><Text text={s.step} hrefFor={hrefFor} /></li>
        ))}
      </ol>
      {p.assumed && <p className={styles.assumed}>I am assuming: {p.assumed}</p>}
      {p.changes && p.changes.length > 0 && <p className={styles.small}>It would change {p.changes.length} {p.changes.length === 1 ? 'fact' : 'facts'}.</p>}
      {waiting && (
        <div className={styles.row}>
          <Button variant="accent" onPress={() => setAnswer('yes')}>Yes, proceed</Button>
          <Button variant="secondary" style="outline" onPress={() => setAnswer('no')}>No, change the plan</Button>
        </div>
      )}
      {answer && <p className={styles.small}>{answer === 'yes' ? 'Approved. The mock does not run it.' : 'Tell the assistant what to change.'}</p>}
    </div>
  );
}

export function ChatPanel({ mode, onClose, hrefFor, about }: Props) {
  const [draft, setDraft] = useState(about ? `Tell me more about this fact: ${about}` : '');
  const strip = (t: string) => t.replace(/^Plan:\n(?:\d+\..*\n)+\n?/, '').replace(/(?:^|\n\n)I am assuming:[^\n]*/, '');
  return (
    <aside className={`${styles.root} ${mode === 'drawer' ? styles.drawer : styles.docked}`} aria-label="Chat">
      <header className={styles.head}>
        <h2 className={styles.title}>Ask about this bid</h2>
        <ActionButton isQuiet aria-label="Close the chat" onPress={onClose}><Close /></ActionButton>
      </header>
      <div className={styles.log} role="log">
        {chat.map((m) => (
          <div key={m.id} className={`${styles.msg} ${m.role === 'user' ? styles.user : styles.bot}`}>
            {m.role === 'assistant' && m.tools.length > 0 && (
              <ul className={styles.tools}>{m.tools.map((t, i) => <li key={i}>{t.label}</li>)}</ul>
            )}
            {m.role === 'assistant' && <PlanCard m={m} hrefFor={hrefFor} />}
            {strip(m.text).trim() && <p className={styles.text}><Text text={strip(m.text).trim()} hrefFor={hrefFor} /></p>}
          </div>
        ))}
      </div>
      <form className={styles.form} onSubmit={(e) => { e.preventDefault(); ToastQueue.neutral('The mock does not call a model', { timeout: 3000 }); }}>
        <TextField aria-label="Message" value={draft} onChange={setDraft} width="100%" placeholder="Ask about a fact, a date or a conflict" />
        <Button type="submit" variant="accent" isDisabled={!draft.trim()}>Send</Button>
      </form>
    </aside>
  );
}
