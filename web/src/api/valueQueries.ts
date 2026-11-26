// The values of a bid (one current value for each key) and setting one.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { getJson, writeJson } from './http';
import { changed } from './changed';
import { keys } from './queries';
import type { Value, ValueBody } from './types';

export const useValues = (bid: string, enabled = true) =>
  useQuery({ queryKey: keys.values(bid), enabled, queryFn: async () => (await getJson<{ values: Value[] }>(`/bids/${bid}/values`)).values });

export function useSetValue(bid: string) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (v: { key: string; body: ValueBody }) => writeJson<Value>('PUT', `/bids/${bid}/values/${encodeURIComponent(v.key)}`, v.body),
    onSuccess: () => changed(qc, bid),
  });
}
