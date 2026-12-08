import { useEffect, useRef } from 'react';
import { Button, Content, Heading, InlineAlert } from '@adobe/react-spectrum';
import { useStatus } from '../api/queries';
import { mentionOf, modeLine, placeholderFor, withoutMention } from '../lib/homeChatView';
import { BidPicker, type PickerKeys } from './BidPicker';
import { ContextBar } from './ContextBar';
import { useHomeChatState } from './HomeChatContext';
import styles from './Picker.module.css';

/** The message box of the Bids-page chat: the narrative proposals in the chat on top, the text, the mode line and Send. Typing `@` opens the picker. */
export function HomeComposer() {
  const { context, add, bids, nameOf, draft, setDraft, send, stream } = useHomeChatState();
  const status = useStatus();
  const area = useRef<HTMLTextAreaElement>(null);
  const keys = useRef<PickerKeys>(null);
  const noKey = status.data !== undefined && !status.data.has_key;
  const mention = mentionOf(draft);
  const names = context.map(nameOf);
  useEffect(() => {
    const a = area.current;
    if (!a) return;
    a.style.height = 'auto';
    a.style.height = `${Math.min(a.scrollHeight, 180)}px`;
  }, [draft]);
  const pick = (id: string) => { add(id); setDraft(withoutMention(draft)); area.current?.focus(); };
  const submit = () => { if (draft.trim() && !stream.sending && !noKey) { send(draft.trim()); setDraft(''); } };
  return (
    <div className={styles.composer}>
      {noKey && (
        <InlineAlert variant="notice">
          <Heading>Chat is switched off</Heading>
          <Content>No API key is set on the server, so the assistant cannot answer.</Content>
        </InlineAlert>
      )}
      <div className={styles.box}>
        {mention !== null && bids && (
          <div className={styles.mentions}>
            <BidPicker bids={bids} context={context} query={mention} label="Narrative proposals to add" keys={keys} onPick={pick} />
          </div>
        )}
        <ContextBar onPicked={() => area.current?.focus()} />
        <textarea
          ref={area} className={styles.input} aria-label="Message" rows={1} value={draft} disabled={noKey}
          placeholder={placeholderFor(names)}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (mention !== null && keys.current?.onKeyDown(e)) return;
            if (mention !== null && e.key === 'Escape') { setDraft(withoutMention(draft)); return; }
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submit(); }
          }}
        />
        <div className={styles.foot}>
          <p className={styles.mode}>{modeLine(names)}</p>
          <span className={styles.hint}>Enter to send</span>
          <Button variant="accent" aria-label="Send" isDisabled={noKey || stream.sending || !draft.trim()} onPress={submit}>Send</Button>
        </div>
      </div>
    </div>
  );
}
