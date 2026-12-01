import { useMemo, useState } from 'react';
import { Button, Cell, Column, Row, TableBody, TableHeader, TableView } from '@adobe/react-spectrum';
import { useDeleteSessions, useSession, useSessions } from '../api/devQueries';
import { defaultSession, secondsWords, sessionStart, turnsOf } from '../lib/devView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import styles from './DeveloperPage.module.css';
import { SessionStrip, TurnCards } from './ChatTurns';

/** A session: its totals, then each question with what answering it took and the steps that did. */
function Session({ bid, id }: { bid: string; id: string }) {
  const q = useSession(bid, id);
  const events = useMemo(() => q.data ?? [], [q.data]);
  const turns = useMemo(() => turnsOf(events), [events]);
  if (q.isError) return <InlineError title="The session could not be loaded" error={q.error} />;
  if (q.data && turns.length === 0) return <p className={styles.note}>No question was asked in this session.</p>;
  return (
    <>
      <SessionStrip turns={turns} />
      <TurnCards turns={turns} events={events} />
    </>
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
          <Column key="turns" align="end">Answered</Column>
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
      {id && <Session key={id} bid={bid} id={id} />}
    </>
  );
}
