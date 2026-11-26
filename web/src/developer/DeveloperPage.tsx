import { Item, TabList, TabPanels, Tabs } from '@adobe/react-spectrum';
import { useSearchParams } from 'react-router';
import { PageHead } from '../ui/PageHead';
import page from '../ui/Page.module.css';
import { ChatLog } from './ChatLog';
import styles from './DeveloperPage.module.css';
import { Costs, RunReport } from './Reports';

const TABS = ['report', 'costs', 'chat'];

/** How the bid was read and what it cost, and the chat's log. Not needed to use the facts. */
export function DeveloperPage() {
  const [params, setParams] = useSearchParams();
  const asked = params.get('tab') ?? '';
  const tab = TABS.includes(asked) ? asked : 'report';
  return (
    <div className={page.page}>
      <PageHead title="Developer" sub="How the bid was read and what it cost. Not needed to use the facts." />
      <div className={page.card}>
        <Tabs aria-label="Developer" selectedKey={tab} onSelectionChange={(k) => setParams({ tab: String(k) }, { replace: true })}>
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
