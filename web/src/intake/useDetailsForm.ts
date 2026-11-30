import { useState } from 'react';
import { usePatchBid } from '../api/queries';
import type { Bid } from '../api/types';
import { detailsOf, detailsPatch, type Details } from '../lib/detailsView';

/** The details as typed, and the save that sends what changed. */
export function useDetailsForm(bid: Bid) {
  const [values, setValues] = useState<Details>(() => detailsOf(bid));
  const patch = usePatchBid(bid.bid_id);
  const save = async (): Promise<void> => {
    const changes = detailsPatch(bid, values);
    if (Object.keys(changes).length) await patch.mutateAsync(changes);
  };
  return { values, set: (p: Partial<Details>) => setValues({ ...values, ...p }), save, saving: patch.isPending, error: patch.error };
}

export type DetailsForm = ReturnType<typeof useDetailsForm>;
