import { useMemo, useState } from 'react';
import { ActionGroup, Item, Menu, MenuTrigger, ActionButton, Picker, SearchField, Switch, ToastQueue, Button, ToggleButton } from '@adobe/react-spectrum';
import { facts, allFacts, type Fact, type FactItem } from '../durham';
import { Chip, LevelChip, StatusChip } from '../ui/Chip';
import { Link, href, useRoute, withQuery } from '../router';
import { SHORT, VIEWS, categoryName, filterItems, pageText, parseFilters, type ViewName } from '../factsView';
import { ChatPanel } from './ChatPanel';
import { FactDetail } from './FactDetail';
import styles from './FactsPage.module.css';

const PAGE = 60;
const BASE = '/bids/durham/facts';

function FactRow({ f, to, open, nested }: { f: Fact; to: string; open: boolean; nested?: boolean }) {
  return (
    <Link to={to} className={`${styles.row} ${open ? styles.open : ''} ${nested ? styles.nested : ''} ${f.flags.includes('replaced') ? styles.replaced : ''}`} aria-current={open ? 'true' : undefined}>
      <LevelChip level={f.level} />
      <span className={styles.body}>
        <span className={styles.text}>{f.text}</span>
        <span className={styles.meta}>
          {categoryName(f.category)}{pageText(f.citations[0]) && ` · ${pageText(f.citations[0])}`}
          {f.citations.some((c) => c.visibility === 'internal') && <Chip tone="internal">Internal</Chip>}
        </span>
      </span>
      <span className={styles.tags}>
        <StatusChip status={f.status} />
        {f.flags.filter((x) => x !== 'post-award').map((fl) => <Chip key={fl} tone={fl === 'risk' ? 'bad' : fl === 'mandatory' ? 'warn' : 'neutral'}>{fl}</Chip>)}
        {f.post_award && <Chip tone="info">After award</Chip>}
      </span>
    </Link>
  );
}

function ItemBlock({ it, hrefFor, openId }: { it: FactItem; hrefFor: (id: string) => string; openId: string }) {
  if (it.facts.length === 1) return <FactRow f={it.facts[0]} to={hrefFor(it.facts[0].fact_id)} open={openId === it.facts[0].fact_id} />;
  return (
    <div className={styles.group}>
      <div className={styles.groupHead}>{it.kind === 'same' ? `Stated in ${it.facts.length} places` : `A list of ${it.facts.length}`}: {it.title}</div>
      {it.facts.map((f) => <FactRow key={f.fact_id} f={f} to={hrefFor(f.fact_id)} open={openId === f.fact_id} nested />)}
    </div>
  );
}

export function FactsPage() {
  const { query, go } = useRoute();
  const variant = query.get('v') === 'b' ? 'b' : 'a';
  const openId = query.get('fact') ?? '';
  const chatOpen = query.get('chat') === '1';
  const x = parseFilters(query);
  const [shown, setShown] = useState(PAGE);
  const [about, setAbout] = useState('');
  const items = useMemo(() => filterItems(x), [query.toString()]); // eslint-disable-line react-hooks/exhaustive-deps
  const count = items.reduce((n, it) => n + it.facts.length, 0);
  const set = (change: Record<string, string | undefined>, replace = true) => go(href(BASE, withQuery(query, change)), { replace });
  const hrefFor = (id: string) => href(BASE, withQuery(query, { fact: id }));
  const listHref = href(BASE, withQuery(query, { fact: undefined }));
  const replacedCount = allFacts.filter((f) => f.flags.includes('replaced')).length;

  const filters = (
    <div className={styles.filters}>
      <div className={styles.line}>
        <SearchField aria-label="Search the facts" value={x.q} onChange={(v) => set({ q: v })} width="size-3400" placeholder="Search the facts" />
        <Picker aria-label="View" selectedKey={x.view} onSelectionChange={(k) => set({ view: k === 'All' ? undefined : String(k) })} width="size-2000">
          {VIEWS.map((v: ViewName) => <Item key={v}>{v === 'All' ? 'All facts' : v === 'Bid' ? 'Bid facts' : 'After award'}</Item>)}
        </Picker>
        <Picker aria-label="Document" selectedKey={x.doc || 'all'} onSelectionChange={(k) => set({ doc: k === 'all' ? undefined : String(k) })} width="size-3000">
          {[{ no: 'all', file_name: 'All documents' }, ...facts.documents.map((d) => ({ no: String(d.no), file_name: d.file_name }))].map((d) => <Item key={d.no}>{d.file_name}</Item>)}
        </Picker>
        <Picker aria-label="Flag" selectedKey={x.flag || 'all'} onSelectionChange={(k) => set({ flag: k === 'all' ? undefined : String(k) })} width="size-2000">
          {['all', 'mandatory', 'risk', 'desirable', 'unclear', 'post-award'].map((fl) => <Item key={fl}>{fl === 'all' ? 'Any flag' : fl}</Item>)}
        </Picker>
        <Switch isSelected={x.hideReplaced} onChange={(on) => set({ replaced: on ? undefined : 'show' })}>Hide replaced ({replacedCount})</Switch>
        <span className={styles.grow} />
        <MenuTrigger>
          <ActionButton>Export CSV</ActionButton>
          <Menu onAction={(k) => ToastQueue.neutral(`The mock does not download the ${String(k)} file`, { timeout: 3000 })}>
            <Item key="team">For the team (all citations)</Item>
            <Item key="external">For the buyer (no internal citations)</Item>
          </Menu>
        </MenuTrigger>
        <Button variant="primary" style="outline" onPress={() => set({ chat: chatOpen ? undefined : '1' }, false)}>{chatOpen ? 'Hide chat' : 'Ask in chat'}</Button>
      </div>
      <div className={styles.cats} role="group" aria-label="Category">
        {Object.entries(facts.by_category).map(([code, n]) => (
          <ToggleButton key={code} isSelected={x.cats.includes(code)} aria-label={categoryName(code)}
            onChange={(on) => set({ cats: (on ? [...x.cats, code] : x.cats.filter((c) => c !== code)).join(',') })}>
            {SHORT[code] ?? code} {n}
          </ToggleButton>
        ))}
      </div>
    </div>
  );

  const list = (
    <>
      <div className={styles.count} role="status">{count} {count === 1 ? 'fact' : 'facts'}{x.cats.length || x.q || x.flag || x.doc || x.view !== 'All' ? ' match' : ''}. Showing {Math.min(shown, items.length)} {items.length === 1 ? 'item' : 'items'}.</div>
      <div className={styles.list}>
        {items.slice(0, shown).map((it) => <ItemBlock key={it.facts[0].fact_id} it={it} hrefFor={hrefFor} openId={openId} />)}
        {items.length === 0 && <div className={styles.none}>No fact matches these filters.</div>}
        {items.length > shown && <div className={styles.more}><Button variant="secondary" onPress={() => setShown(shown + PAGE)}>Show {PAGE} more</Button></div>}
      </div>
    </>
  );

  const detail = openId && (
    <FactDetail
      factId={openId}
      mode={variant === 'a' ? 'panel' : 'page'}
      backTo={listHref}
      onClose={() => go(listHref)}
      onAsk={(f) => { setAbout(f.text); set({ chat: '1' }, false); }}
      hrefFor={hrefFor}
    />
  );
  const chat = chatOpen && <ChatPanel key={about} mode={variant === 'a' ? 'drawer' : 'docked'} about={about} onClose={() => set({ chat: undefined }, false)} hrefFor={hrefFor} />;

  const switcher = (
    <div className={styles.mockBar}>
      <span>Mock: two layouts to choose from</span>
      <ActionGroup aria-label="Layout" selectionMode="single" disallowEmptySelection density="compact" selectedKeys={[variant]} onSelectionChange={(k) => set({ v: [...k][0] === 'b' ? 'b' : undefined }, false)}>
        <Item key="a">A: wide panel, chat drawer</Item>
        <Item key="b">B: detail in the page, chat docked</Item>
      </ActionGroup>
    </div>
  );

  if (variant === 'a') {
    return (
      <div className={styles.root}>
        {switcher}
        <div className={styles.stage}>
          <div className={`${styles.scroll} ${openId ? styles.withPanel : ''}`}>
            <div className={styles.inner}>
              <h1 className={styles.title}>Facts</h1>
              {filters}
              {list}
            </div>
          </div>
          {openId && <div className={styles.panel}>{detail}</div>}
          {chat}
        </div>
      </div>
    );
  }
  return (
    <div className={styles.root}>
      {switcher}
      <div className={styles.stage}>
        <div className={styles.scroll}>
          <div className={styles.inner}>
            {openId ? detail : (<><h1 className={styles.title}>Facts</h1>{filters}{list}</>)}
          </div>
        </div>
        {chat}
      </div>
    </div>
  );
}
