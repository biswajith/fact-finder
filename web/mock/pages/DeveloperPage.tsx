import { Cell, Column, Item, Row, TableBody, TableHeader, TableView, TabList, TabPanels, Tabs } from '@adobe/react-spectrum';
import { chatSession, chatSessions, report } from '../durham';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { href, useRoute } from '../router';
import styles from './DeveloperPage.module.css';

const n = (x: number) => x.toLocaleString('en-GB');
const sec = (x: number) => (x < 90 ? `${x.toFixed(1)} s` : `${(x / 60).toFixed(1)} min`);

function RunReport() {
  const docs = report.documents;
  return (
    <>
      <div className={styles.stats}>
        <div className={styles.stat}><div className={styles.v}>{n(report.build.facts)}</div><div className={styles.l}>facts in the bid</div></div>
        <div className={styles.stat}><div className={styles.v}>{report.build.documents.length}</div><div className={styles.l}>documents read</div></div>
        <div className={styles.stat}><div className={styles.v}>{report.build.pages}</div><div className={styles.l}>pages</div></div>
      </div>
      <TableView aria-label="Run report" height={Math.min(420, 56 + docs.length * 48)} marginTop="size-200">
        <TableHeader>
          <Column key="doc" width="3fr">Document</Column>
          <Column key="facts" align="end">Facts</Column>
          <Column key="votes" align="end">Readings per point</Column>
          <Column key="agreed" align="end">Readings agreed</Column>
          <Column key="split" align="end">Readings split</Column>
          <Column key="calls" align="end">Model calls</Column>
          <Column key="secs" align="end">Time</Column>
        </TableHeader>
        <TableBody items={docs}>
          {(d) => (
            <Row key={d.no}>
              <Cell>{`d${d.no} ${d.doc_id}`}</Cell>
              <Cell>{d.report.facts}</Cell>
              <Cell>{d.report.votes}</Cell>
              <Cell>{d.report.facts_votes_agreed}</Cell>
              <Cell>{d.report.facts_votes_split}</Cell>
              <Cell>{d.calls}</Cell>
              <Cell>{sec(d.report.seconds.total)}</Cell>
            </Row>
          )}
        </TableBody>
      </TableView>
    </>
  );
}

function Costs() {
  const docs = report.documents;
  const inT = docs.reduce((a, d) => a + d.input_tokens, 0);
  const outT = docs.reduce((a, d) => a + d.output_tokens, 0);
  return (
    <>
      <div className={styles.stats}>
        <div className={styles.stat}><div className={styles.v}>{n(inT)}</div><div className={styles.l}>input tokens</div></div>
        <div className={styles.stat}><div className={styles.v}>{n(outT)}</div><div className={styles.l}>output tokens</div></div>
        <div className={styles.stat}><div className={styles.v}>${report.summaries_cost_usd.toFixed(2)}</div><div className={styles.l}>writing the summaries</div></div>
      </div>
      <TableView aria-label="Tokens per document" height={Math.min(320, 56 + docs.length * 48)} marginTop="size-200">
        <TableHeader>
          <Column key="doc" width="3fr">Document</Column>
          <Column key="in" align="end">Input tokens</Column>
          <Column key="out" align="end">Output tokens</Column>
          <Column key="calls" align="end">Calls</Column>
        </TableHeader>
        <TableBody items={docs}>
          {(d) => <Row key={d.no}><Cell>{`d${d.no} ${d.doc_id}`}</Cell><Cell>{n(d.input_tokens)}</Cell><Cell>{n(d.output_tokens)}</Cell><Cell>{d.calls}</Cell></Row>}
        </TableBody>
      </TableView>
      <p className={styles.note}>The server reports tokens per document, not dollars. A dollar figure appears only in the estimate before a read.</p>
    </>
  );
}

function ChatLog() {
  const events = chatSession.events;
  return (
    <>
      <TableView aria-label="Chat sessions" height={56 + chatSessions.length * 48}>
        <TableHeader>
          <Column key="started" width="2fr">Started</Column>
          <Column key="turns" align="end">Turns</Column>
          <Column key="llm" align="end">Model calls</Column>
          <Column key="tools" align="end">Tool calls</Column>
          <Column key="secs" align="end">Time</Column>
        </TableHeader>
        <TableBody items={chatSessions}>
          {(s) => (
            <Row key={s.session_id}>
              <Cell>{`${new Date(s.started).toLocaleString('en-GB')}${s.current ? ' (current)' : ''}`}</Cell>
              <Cell>{s.turns}</Cell><Cell>{s.totals.llm_calls}</Cell><Cell>{s.totals.tool_calls}</Cell><Cell>{sec(s.totals.seconds)}</Cell>
            </Row>
          )}
        </TableBody>
      </TableView>
      <h3 className={styles.h}>Events of the session</h3>
      <ol className={styles.events}>
        {events.map((e) => (
          <li key={e.seq} className={styles.event}>
            <span className={styles.kind}>{e.event.replace('_', ' ')}</span>
            <span className={styles.what}>
              {e.event === 'user_message' || e.event === 'assistant_message' ? String(e.text).slice(0, 160)
                : e.event === 'tool' ? `${String(e.name)}: ${String(e.summary)}`
                : e.event === 'llm_call' ? `${String(e.purpose)}, round ${String(e.round)}, ${String(e.messages)} messages`
                : ''}
            </span>
          </li>
        ))}
      </ol>
    </>
  );
}

export function DeveloperPage() {
  const { query, go } = useRoute();
  const tab = ['report', 'costs', 'chat'].includes(query.get('tab') ?? '') ? (query.get('tab') as string) : 'report';
  return (
    <div className={page.page}>
      <PageHead title="Developer" sub="How the bid was read and what it cost. Not needed to use the facts." />
      <div className={page.card}>
        <Tabs aria-label="Developer" selectedKey={tab} onSelectionChange={(k) => go(href('/bids/durham/dev', { tab: String(k) }), { replace: true })}>
          <TabList>
            <Item key="report">Run report</Item>
            <Item key="costs">Costs</Item>
            <Item key="chat">Chat log</Item>
          </TabList>
          <TabPanels>
            <Item key="report"><div className={styles.panel}><RunReport /></div></Item>
            <Item key="costs"><div className={styles.panel}><Costs /></div></Item>
            <Item key="chat"><div className={styles.panel}><ChatLog /></div></Item>
          </TabPanels>
        </Tabs>
      </div>
    </div>
  );
}
