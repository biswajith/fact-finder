// What the pages show besides text (DECISIONS 1.16): a document's pictures with their readings, a whole table, and the
// address of a picture's image. Read-only: a document's pictures change only when it is read again.
import { useQuery } from '@tanstack/react-query';
import { getJson } from './http';
import { keys } from './queries';
import type { Pictures, WholeTable } from './types';

export const usePictures = (bid: string, no: number, enabled = true) =>
  useQuery({ queryKey: keys.pictures(bid, no), enabled, queryFn: () => getJson<Pictures>(`/bids/${bid}/documents/${no}/pictures`), staleTime: Infinity });

export const useTable = (bid: string, no: number, unit: string, enabled = true) =>
  useQuery({
    queryKey: keys.table(bid, no, unit), enabled,
    queryFn: () => getJson<WholeTable>(`/bids/${bid}/documents/${no}/tables/${encodeURIComponent(unit)}`), staleTime: Infinity,
  });

/** The image of a picture (a reading's ID gives its picture), taken from the uploaded file. */
export const pictureUrl = (bid: string, no: number, unit: string): string =>
  `/api/bids/${bid}/documents/${no}/pictures/${encodeURIComponent(unit)}.png`;
