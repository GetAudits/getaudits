import { useHost } from "@getaudits/host-contract";
import { useCallback, useMemo } from "react";
import { useSearchParams } from "react-router";
import { analyticsFetch } from "../api/client";
import type { Options } from "../api/generated/analytics/types.gen";
import { useResource } from "../shared/useResource";
import { activeCount, apiQuery, isoToday, readFilters, writeFilters, type Filters } from "./filters";

/** The page's filters from the address; `apply` and `reset` push a new address entry. */
export function useFilters() {
  const [params, setParams] = useSearchParams();
  const today = isoToday();
  const search = params.toString();
  const filters = useMemo(() => readFilters(new URLSearchParams(search), today), [search, today]);
  const apply = useCallback(
    (next: Filters) => setParams((current) => writeFilters(current, next, today)),
    [setParams, today],
  );
  const reset = useCallback(
    () => setParams((current) => writeFilters(current, readFilters(new URLSearchParams(), today), today)),
    [setParams, today],
  );
  const query = useCallback(
    (extra?: Record<string, string | undefined>) => apiQuery(new URLSearchParams(search), extra),
    [search],
  );
  return { filters, apply, reset, query, search, active: activeCount(new URLSearchParams(search), today), today };
}

/** The filter lists, from the analytics service (inside the user's access). */
export function useOptions() {
  const { apiClient } = useHost();
  return useResource((signal) => analyticsFetch<Options>(apiClient, "/options", { signal }), "options");
}
