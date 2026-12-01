import { createContext, useContext } from 'react';
import type { Bid } from '../api/types';

/** The bid the shell loaded, for everything the shell renders: the page in its Outlet and the chat docked beside it. */
export const CurrentBid = createContext<Bid | null>(null);

/** The bid of the URL, loaded once by the shell. Only parts the bid shell renders call this, and it renders them once the bid has loaded. */
export function useCurrentBid(): Bid {
  const bid = useContext(CurrentBid);
  if (!bid) throw new Error('useCurrentBid is used outside the bid shell');
  return bid;
}
