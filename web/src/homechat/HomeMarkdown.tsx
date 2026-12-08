import ReactMarkdown, { defaultUrlTransform } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { citeOf, linkifyCites, splitHomeBlocks } from '../lib/homeBlocks';
import md from '../chat/Markdown.module.css';
import { HomeCite, HomeOpen } from './HomeCite';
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

/** An answer of the Bids-page chat: Markdown text with inline cites as chips, a source line as a chip, and "Open <name>" buttons. */
export function HomeMarkdown({ text, streaming = false }: { text: string; streaming?: boolean }) {
  return (
    <>
      {splitHomeBlocks(text, { streaming }).map((p, i) =>
        p.kind === 'text' ? <Text key={i} text={p.text} />
          : p.kind === 'source' ? <div key={i} className={styles.sourceLine}><HomeCite bid={p.bid} factId={p.factId} /></div>
            : <HomeOpen key={i} bid={p.bid} />)}
    </>
  );
}
