import { ChatDock } from '../chat/ChatDock';
import { useChatDraft } from '../chat/ChatStreamContext';
import type { Bid } from '../api/types';
import { countFacts, countText, docLabels, isFiltered, linkTo, withParams, type FactFilters } from '../lib/factsView';
import { useCurrentBid } from '../shell/useCurrentBid';
import { InlineError } from '../ui/InlineError';
import { AddFactButton } from './AddFactDialog';
import { FactDetail } from './FactDetail';
import { FactList } from './FactList';
import styles from './FactsPage.module.css';
import { FilterBar } from './FilterBar';
import { useFactFilters } from './useFactFilters';
import { useFactHref } from './useFactHref';
import { useFactsList } from './useFactsList';

interface Props { bid: Bid; filters: FactFilters; set: (c: Record<string, string | undefined>, replace?: boolean) => void; chatOpen: boolean }

/** The filtered list with its filters, count and "Show more". */
function FactsHome({ bid, filters, set, chatOpen }: Props) {
  const { list, items, replacedCount, more, showMore } = useFactsList(bid.bid_id, filters);
  const hrefFor = useFactHref(bid.bid_id);
  const count = countFacts(items);
  return (
    <>
      <h1 className={styles.title}>Facts <AddFactButton bid={bid.bid_id} to={hrefFor} /></h1>
      {list.isError && <InlineError title="The facts could not be loaded" error={list.error} />}
      <FilterBar bid={bid.bid_id} filters={filters} set={set} documents={list.data?.documents ?? []} byCategory={list.data?.by_category ?? {}} replacedCount={replacedCount} chatOpen={chatOpen} />
      <div className={styles.count} role="status">{list.data ? countText(count, list.data.total, more, isFiltered(filters)) : 'Loading the facts...'}</div>
      <FactList bid={bid.bid_id} items={items} more={more} onMore={showMore} hrefFor={hrefFor} openId="" labels={docLabels(bid.documents)} />
    </>
  );
}

/** The facts of the bid. `?fact=` opens one in the main column, `?chat=1` docks the chat on the right; filters are in the URL too. */
export function FactsPage() {
  const bid = useCurrentBid();
  const { params, filters, set } = useFactFilters();
  const { set: setDraft } = useChatDraft();
  const hrefFor = useFactHref(bid.bid_id);
  const openId = params.get('fact') ?? '';
  const chatOpen = params.get('chat') === '1';
  return (
    <div className={styles.stage}>
      <div className={styles.scroll}>
        <div className={styles.inner}>
          {openId ? (
            <FactDetail bid={bid.bid_id} factId={openId} backTo={linkTo(`/bids/${bid.bid_id}/facts`, withParams(params, { fact: undefined }))}
              labels={docLabels(bid.documents)} hrefFor={hrefFor}
              onAsk={(f) => { setDraft(`About [${f.fact_id}]: `); set({ chat: '1' }, false); }} />
          ) : <FactsHome bid={bid} filters={filters} set={set} chatOpen={chatOpen} />}
        </div>
      </div>
      {chatOpen && <ChatDock bid={bid.bid_id} onClose={() => set({ chat: undefined }, false)} />}
    </div>
  );
}
