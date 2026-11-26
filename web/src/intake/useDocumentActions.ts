import { usePatchDocument, useRemoveDocument } from '../api/queries';
import type { DocumentPatch } from '../api/types';

/** The writes the documents table makes: confirm some documents, change one, remove some. A confirmed document shows it in its row
 *  and in the step's rail, so there is no toast to linger across the steps (a toast is for a background job only). */
export function useDocumentActions(bidId: string) {
  const patch = usePatchDocument(bidId);
  const remove = useRemoveDocument(bidId);
  return {
    error: patch.error ?? remove.error,
    confirm: (nos: number[]): Promise<void> => Promise.all(nos.map((no) => patch.mutateAsync({ no, patch: { confirmed: true } })))
      .then(() => undefined, () => undefined),
    change: (no: number, p: DocumentPatch): void => patch.mutate({ no, patch: p }),
    remove: (nos: number[]): Promise<void> => Promise.all(nos.map((no) => remove.mutateAsync(no))).then(() => undefined, () => undefined),
  };
}

export type DocumentActions = ReturnType<typeof useDocumentActions>;
