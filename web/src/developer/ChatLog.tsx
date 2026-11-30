import { useState } from 'react';
import { Button, Cell, Column, Row, TableBody, TableHeader, TableView } from '@adobe/react-spectrum';
import { useDeleteSessions, useSession, useSessions } from '../api/devQueries';
import { defaultSession, eventName, eventWords, secondsWords, sessionStart } from '../lib/devView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import styles from './DeveloperPage.module.css';

function Events({ bid, id }: { bid: string; id: string }) {
  const q = useSession(bid, id);
  if (q.isError) return <InlineError title="The session could not be loaded" error={q.error} />;
  return (
    <ol className={styles.events} aria-label="Events of the session">
      {(q.data ?? []).map((e) => (
        <li key={e.seq} className={styles.event}><span className={styles.kind}>{eventName(e)}</span><span className={styles.what}>{eventWords(e)}</span></li>
      ))}
    </ol>
  );
}

/** The chat's sessions, and the events of the one picked: what was said, which model calls and tools ran. */
export function ChatLog() {
  const bid = useCurrentBid().bid_id;
  const sessions = useSessions(bid);
  const remove = useDeleteSessions(bid);
  const [picked, setPicked] = useState('');
  const list = sessions.data ?? [];
  const id = list.some((s) => s.session_id === picked) ? picked : defaultSession(list);
  if (sessions.isError) return <InlineError title="The chat log could not be loaded" error={sessions.error} />;
  if (sessions.data && list.length === 0) return <p className={styles.note}>The chat has not been used yet.</p>;
  return (
    <>
      <TableView aria-label="Chat sessions" selectionMode="single" disallowEmptySelection selectedKeys={id ? [id] : []} height={Math.min(300, 56 + list.length * 48)}
        onSelectionChange={(k) => setPicked(k === 'all' ? '' : String([...k][0] ?? ''))}>
        <TableHeader>
          <Column key="started" width="2fr">Started</Column>
          <Column key="turns" align="end">Turns</Column>
          <Column key="llm" align="end">Model calls</Column>
          <Column key="tools" align="end">Tool calls</Column>
          <Column key="secs" align="end">Time</Column>
        </TableHeader>
        <TableBody items={list}>
          {(s) => <Row key={s.session_id}><Cell>{sessionStart(s)}</Cell><Cell>{s.turns}</Cell><Cell>{s.totals.llm_calls}</Cell><Cell>{s.totals.tool_calls}</Cell><Cell>{secondsWords(s.totals.seconds)}</Cell></Row>}
        </TableBody>
      </TableView>
      <div className={styles.tools}>
        <Button variant="secondary" isDisabled={!id || remove.isPending} onPress={() => remove.mutate(id)}>Delete this session</Button>
        <Button variant="negative" style="outline" isDisabled={remove.isPending} onPress={() => remove.mutate(undefined)}>Delete all sessions</Button>
      </div>
      {remove.isError && <InlineError title="Could not delete" error={remove.error} />}
      <h3 className={styles.h}>Events of the session</h3>
      {id && <Events bid={bid} id={id} />}
    </>
  );
}
