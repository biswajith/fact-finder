import { useRef, useState } from 'react';
import { useUpload } from '../api/queries';
import { accepts, type Upload } from '../lib/intakeView';

/** The files being added to a bid: each shows as a row until the server's document replaces it, or as a failed row to retry. */
export function useUploads(bidId: string, accepted: readonly string[]) {
  const send = useUpload(bidId);
  const [items, setItems] = useState<Upload[]>([]);
  const [refused, setRefused] = useState<string[]>([]);
  const files = useRef(new Map<string, File>());
  const counter = useRef(0);

  const drop = (key: string) => setItems((rows) => rows.filter((u) => u.key !== key));
  const mark = (key: string, patch: Partial<Upload>) => setItems((rows) => rows.map((u) => (u.key === key ? { ...u, ...patch } : u)));

  const run = (key: string, file: File): void => {
    mark(key, { state: 'working', error: '' });
    send.mutateAsync(file).then(() => { files.current.delete(key); drop(key); }, (e: unknown) => {
      mark(key, { state: 'failed', error: e instanceof Error ? e.message : String(e) });
    });
  };

  // Until the server's list of suffixes has loaded, every file goes up and the server refuses a wrong type itself.
  const wanted = (f: File): boolean => accepted.length === 0 || accepts(accepted, f.name);
  const add = (list: File[]): void => {
    setRefused(list.filter((f) => !wanted(f)).map((f) => f.name));
    for (const file of list.filter(wanted)) {
      if (items.some((u) => u.name === file.name && u.state === 'working')) continue; // still on its way: not sent a second time
      counter.current += 1;
      const key = `up-${counter.current}`;
      files.current.set(key, file);
      setItems((rows) => [...rows, { key, name: file.name, state: 'working', error: '' }]);
      run(key, file);
    }
  };

  const retry = (key: string): void => {
    const file = files.current.get(key);
    if (file) run(key, file);
  };
  const dismiss = (key: string): void => { files.current.delete(key); drop(key); };

  return { items, refused, add, retry, dismiss };
}

export type Uploads = ReturnType<typeof useUploads>;
