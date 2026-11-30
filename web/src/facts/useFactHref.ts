import { useParams, useSearchParams } from 'react-router';
import { linkTo, withParams } from '../lib/factsView';

/** The link that opens a fact on the facts page, keeping the filters and the open chat of the page it is on. */
export function useFactHref(): (id: string) => string {
  const { bid = '' } = useParams();
  const [params] = useSearchParams();
  return (id) => linkTo(`/bids/${bid}/facts`, withParams(params, { fact: id }));
}
