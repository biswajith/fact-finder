import ReactMarkdown, { defaultUrlTransform } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { linkifyFactTokens } from '../lib/factTokens';
import { Button } from '@adobe/react-spectrum';
import { splitBlocks } from '../lib/chatBlocks';
import { CalendarBlock } from './CalendarBlock';
import { OutlineBlock } from './OutlineBlock';
import { ChartBlock } from './ChartBlock';
import { CiteChip } from './CiteChip';
import styles from './Markdown.module.css';
import { SourceSnippet } from './SourceSnippet';
import { TableBlock } from '../overview/TableBlock';
import { Timeline } from './Timeline';
import { WriteupBlock } from './WriteupBlock';

const keepFactUrls = (url: string) => (url.startsWith('fact:') ? url : defaultUrlTransform(url));

/** Assistant text as safe Markdown (no raw HTML), with fact ids shown as citation chips. */
function Markdown({ bid, text }: { bid: string; text: string }) {
  return (
    <div className={styles.md}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={keepFactUrls}
        components={{
          a({ href, children }) {
            if (href?.startsWith('fact:')) {
              return <span className={styles.chips}>{href.slice(5).split(',').filter(Boolean).map((id) => <CiteChip key={id} bid={bid} id={id} />)}</span>;
            }
            return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
          },
          table({ children }) {
            return <div className={styles.table}><table>{children}</table></div>;
          },
        }}
      >
        {linkifyFactTokens(text)}
      </ReactMarkdown>
    </div>
  );
}

/** An answer: Markdown parts, with the source, timeline, summary, chart, table, calendar and outline blocks drawn from stored data and the `more` button drawn only when `onMore` is given (the latest answer, DECISIONS 9.43). `streaming` holds back an unfinished block line. */
export function ChatMarkdown({ bid, text, streaming = false, onMore }: { bid: string; text: string; streaming?: boolean; onMore?: (label: string) => void }) {
  return (
    <>
      {splitBlocks(text, { streaming }).map((p, i) =>
        p.kind === 'text' ? <Markdown key={i} bid={bid} text={p.text} />
          : p.kind === 'source' ? <SourceSnippet key={i} bid={bid} factId={p.factId} />
            : p.kind === 'summary' ? <WriteupBlock key={i} bid={bid} writeupId={p.writeupId} pinnable />
              : p.kind === 'chart' ? <ChartBlock key={i} bid={bid} chartId={p.chartId} pinnable />
                : p.kind === 'table' ? <TableBlock key={i} bid={bid} tableId={p.tableId} pinnable />
                : p.kind === 'calendar' ? <CalendarBlock key={i} bid={bid} calendarId={p.calendarId} />
                : p.kind === 'outline' ? <OutlineBlock key={i} bid={bid} outlineId={p.outlineId} />
                : p.kind === 'more' ? (onMore ? <div key={i}><Button variant="secondary" onPress={() => onMore(p.label)}>{p.label}</Button></div> : null)
                : <Timeline key={i} bid={bid} factIds={p.factIds} />)}
    </>
  );
}
