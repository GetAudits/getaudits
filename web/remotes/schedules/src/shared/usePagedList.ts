import { useCallback, useEffect, useState } from "react";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";

export type PagedResult<T> = { items: T[]; total: number };

export type PagedQuery = { page: number; size: number };

export type PagedList<T, Q extends PagedQuery> = {
  query: Q;
  data: PagedResult<T> | null;
  loading: boolean;
  /** Why the last load failed, or null. */
  error: ApiProblem | null;
  reload: () => void;
  /** Merges a filter change and goes back to page 1. */
  filter: (patch: Partial<Omit<Q, "page" | "size">>) => void;
  /** Sets page and size, as DataTable reports them. */
  setPage: (page: number, size: number) => void;
  /** Back to `initial`, keeping the page size. */
  reset: () => void;
};

/**
 * Server-paged list state for a list screen: loads on every query change, cancels a load that a
 * newer one replaces, and keeps the last good page while the next one loads.
 */
export function usePagedList<T, Q extends PagedQuery>(
  initial: Q,
  load: (query: Q, signal: AbortSignal) => Promise<PagedResult<T>>,
): PagedList<T, Q> {
  const [query, setQuery] = useState<Q>(initial);
  const [data, setData] = useState<PagedResult<T> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [reloadKey, setReloadKey] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    load(query, controller.signal).then(
      (page) => {
        setData(page);
        setLoading(false);
      },
      (err: unknown) => {
        if (isAbort(err)) return;
        setError(problemOf(err));
        setLoading(false);
      },
    );
    return () => controller.abort();
  }, [load, query, reloadKey]);

  const reload = useCallback(() => setReloadKey((k) => k + 1), []);
  const filter = useCallback(
    (patch: Partial<Omit<Q, "page" | "size">>) => setQuery((q) => ({ ...q, ...patch, page: 1 })),
    [],
  );
  const setPage = useCallback((page: number, size: number) => setQuery((q) => ({ ...q, page, size })), []);
  const reset = useCallback(() => setQuery((q) => ({ ...initial, size: q.size })), [initial]);

  return { query, data, loading, error, reload, filter, setPage, reset };
}
