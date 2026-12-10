import { ActionButton, Button, Item, Menu, MenuTrigger, Picker, SearchField, Switch, ToggleButton } from '@adobe/react-spectrum';
import { useCategoryNames } from '../api/queries';
import type { FactDocument } from '../api/types';
import { factsCsvUrl } from '../api/factQueries';
import { FLAGS, SHORT, VIEWS, categoryName, serverQuery, viewLabel, type FactFilters, type ViewName } from '../lib/factsView';
import styles from './FactsPage.module.css';
import { useSearchText } from './useFactFilters';

type Change = Record<string, string | undefined>;

interface Props {
  bid: string; filters: FactFilters; set: (c: Change, replace?: boolean) => void; documents: FactDocument[];
  byCategory: Record<string, number>; replacedCount: number; chatOpen: boolean;
}

const ANY = 'all';
const none = (k: unknown): string | undefined => (k === ANY ? undefined : String(k));

/** Search, the view, document and flag, the category toggles, the CSV export and the chat button: all of them in the URL. */
export function FilterBar({ bid, filters: x, set, documents, byCategory, replacedCount, chatOpen }: Props) {
  const names = useCategoryNames();
  const [text, setText] = useSearchText(x, (q) => set({ q }));
  const download = (audience: 'team' | 'external') => window.location.assign(factsCsvUrl(bid, serverQuery(x), audience));
  return (
    <div className={styles.filters}>
      <div className={styles.line}>
        <SearchField aria-label="Search the facts" value={text} onChange={setText} width="size-3400" placeholder="Search the facts" />
        <Picker aria-label="View" selectedKey={x.view} onSelectionChange={(k) => set({ view: k === 'All' ? undefined : String(k) })} width="size-2000">
          {VIEWS.map((v: ViewName) => <Item key={v}>{viewLabel(v)}</Item>)}
        </Picker>
        <Picker aria-label="Document" selectedKey={x.doc || ANY} onSelectionChange={(k) => set({ doc: none(k) })} width="size-3000">
          {[<Item key={ANY}>All documents</Item>, ...documents.map((d) => <Item key={String(d.no)}>{d.label}</Item>)]}
        </Picker>
        <Picker aria-label="Flag" selectedKey={x.flag || ANY} onSelectionChange={(k) => set({ flag: none(k) })} width="size-2000">
          {[<Item key={ANY}>Any flag</Item>, ...FLAGS.map((f) => <Item key={f}>{f}</Item>)]}
        </Picker>
        <Switch isSelected={!x.showReplaced} onChange={(on) => set({ replaced: on ? undefined : 'show' })}>Hide replaced ({replacedCount})</Switch>
        <span className={styles.grow} />
        <MenuTrigger>
          <ActionButton>Export CSV</ActionButton>
          <Menu onAction={(k) => download(k === 'external' ? 'external' : 'team')}>
            <Item key="team">For the team (all citations)</Item>
            <Item key="external">For the buyer (no internal citations)</Item>
          </Menu>
        </MenuTrigger>
        <Button variant="primary" style="outline" onPress={() => set({ chat: chatOpen ? undefined : '1' }, false)}>{chatOpen ? 'Hide chat' : 'Ask in chat'}</Button>
      </div>
      <div className={styles.cats} role="group" aria-label="Category">
        {[...new Set([...Object.keys(byCategory), ...x.cats])].map((code) => (
          <ToggleButton key={code} isSelected={x.cats.includes(code)} aria-label={categoryName(names, code)}
            onChange={(on) => set({ cats: (on ? [...x.cats, code] : x.cats.filter((c) => c !== code)).join(',') })}>
            {SHORT[code] ?? code} {byCategory[code] ?? 0}
          </ToggleButton>
        ))}
      </div>
    </div>
  );
}
