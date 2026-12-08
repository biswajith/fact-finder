import { useEffect, useRef, useState } from 'react';
import { useStatus } from '../api/queries';
import { mentionOf, modeLine, placeholderFor, startersFor, withoutMention } from '../lib/homeChatView';
import { BidPicker, type PickerKeys } from '../homechat/BidPicker';
import { ContextBar } from '../homechat/ContextBar';
import { useHomeChatState } from '../homechat/HomeChatContext';
import { Spark } from './Spark';
import styles from './Home.module.css';

/** The big message box of the home page: the bids in the chat as chips, "Add narrative proposal", `@`, and suggestions for them. Sending hands
 *  the question to the docked chat, which shows the conversation. */
export function HomeBox() {
  const { context, add, ask, bids, nameOf } = useHomeChatState();
  const status = useStatus();
  const [text, setText] = useState('');
  const area = useRef<HTMLTextAreaElement>(null);
  const keys = useRef<PickerKeys>(null);
  const noKey = status.data !== undefined && !status.data.has_key;
  const mention = mentionOf(text);
  const names = context.map(nameOf);
  useEffect(() => {
    const a = area.current;
    if (!a) return;
    a.style.height = 'auto';
    a.style.height = `${Math.min(a.scrollHeight, 200)}px`;
  }, [text]);
  const send = (question: string) => { const q = question.trim(); if (q && !noKey) { ask(context, q); setText(''); } };
  return (
    <>
      <div className={styles.box}>
        {mention !== null && bids && (
          <div className={styles.mentions}>
            <BidPicker bids={bids} context={context} query={mention} label="Narrative proposals to add" keys={keys} onPick={(id) => { add(id); setText(withoutMention(text)); area.current?.focus(); }} />
          </div>
        )}
        <ContextBar up={false} onPicked={() => area.current?.focus()} />
        <textarea
          ref={area} className={styles.input} aria-label="Ask the assistant" rows={1} value={text} disabled={noKey}
          placeholder={placeholderFor(names)}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (mention !== null && keys.current?.onKeyDown(e)) return;
            if (mention !== null && e.key === 'Escape') { setText(withoutMention(text)); return; }
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); send(text); }
          }}
        />
        <div className={styles.boxFoot}>
          <p className={styles.mode}>{noKey ? 'Chat is switched off: no API key is set on the server' : modeLine(names)}</p>
          <button type="button" className={styles.send} aria-label="Send" disabled={noKey || !text.trim()} onClick={() => send(text)}><Spark size={13} white />Ask</button>
        </div>
      </div>
      <div className={styles.pills} role="group" aria-label="Suggested questions">
        {startersFor(context.length).map((s) => <button key={s} type="button" className={styles.pill} disabled={noKey} onClick={() => send(s)}>{s}</button>)}
      </div>
    </>
  );
}
