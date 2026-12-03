import { useSearchParams } from 'react-router';

/** One query parameter as state: its value ('' when absent) and a setter ('' removes it). Other parameters, such as the
 * open assistant (`chat=1`), are kept. */
export function useParam(name: string, { replace = true }: { replace?: boolean } = {}): [string, (value: string) => void] {
  const [params, setParams] = useSearchParams();
  const set = (value: string) =>
    setParams((p) => {
      const next = new URLSearchParams(p);
      if (value) next.set(name, value);
      else next.delete(name);
      return next;
    }, { replace });
  return [params.get(name) ?? '', set];
}
