import ReactMarkdown, { defaultUrlTransform } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { citeOf, linkifyCites, splitHomeBlocks, type OutputKind } from '../lib/homeBlocks';
import md from '../chat/Markdown.module.css';
import { CalendarBlock } from '../chat/CalendarBlock';
import { ChartBlock } from '../chat/ChartBlock';
import { WriteupBlock } from '../chat/WriteupBlock';
import { TableBlock } from '../overview/TableBlock';
import { HomeCite, HomeOpen, useBidName } from './HomeCite';
import styles from './HomeChat.module.css';

const keepCites = (url: string) => (url.startsWith('cite:') ? url : defaultUrlTransform(url));

function Text({ text }: { text: string }) {
  return (
    <div className={md.md}>
      <ReactMarkdown
        remarkPlugins={[remarkGfm]}
        urlTransform={keepCites}
        components={{
          a({ href, children }) {
            const c = citeOf(href);
            return c ? <HomeCite bid={c.bid} factId={c.factId} /> : <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>;
          },
          table({ children }) { return <div className={md.table}><table>{children}</table></div>; },
        }}
      >
        {linkifyCites(text)}
      </ReactMarkdown>
    </div>
  );
}

/** A chart, calendar, table or summary a bid stored, drawn as the bid's own chat draws it, under "From <bid name>". */
function Output({ output, bid, id }: { output: OutputKind; bid: string; id: string }) {
  const { name, gone } = useBidName(bid);
  if (gone) return null;
  return (
    <section className={styles.output} aria-label={`From ${name}`}>
      <p className={styles.from}>From {name}</p>
      {output === 'chart' ? <ChartBlock bid={bid} chartId={id} />
        : output === 'calendar' ? <CalendarBlock bid={bid} calendarId={id} />
          : output === 'table' ? <TableBlock bid={bid} tableId={id} />
            : <WriteupBlock bid={bid} writeupId={id} />}
    </section>
  );
}

/** An answer of the Bids-page chat: Markdown text with inline cites as chips, a source line as a chip, "Open <name>" buttons, and the outputs of its `bids` (a marker for another bid is not drawn). */
export function HomeMarkdown({ text, bids = [], streaming = false }: { text: string; bids?: string[]; streaming?: boolean }) {
  return (
    <>
      {splitHomeBlocks(text, { streaming }).map((p, i) =>
        p.kind === 'text' ? <Text key={i} text={p.text} />
          : p.kind === 'source' ? <div key={i} className={styles.sourceLine}><HomeCite bid={p.bid} factId={p.factId} /></div>
            : p.kind === 'open' ? <HomeOpen key={i} bid={p.bid} />
              : bids.includes(p.bid) ? <Output key={i} output={p.output} bid={p.bid} id={p.id} /> : null)}
    </>
  );
}
