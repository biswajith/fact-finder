import { useOutletContext } from 'react-router';
import type { Bid } from '../api/types';

/** The bid of the URL, loaded once by the shell. */
export const useCurrentBid = (): Bid => useOutletContext<Bid>();
