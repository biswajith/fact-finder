import { useSearchParams } from 'react-router';
import { linkTo, withParams } from '../lib/factsView';

/** The link that opens a fact of `bid` on its facts page, keeping the filters and the open chat of the page it is on. */
export function useFactHref(bid: string): (id: string) => string {
  const [params] = useSearchParams();
  return (id) => linkTo(`/bids/${bid}/facts`, withParams(params, { fact: id }));
}
