import { useEffect, useMemo, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { lookupsApiPlatformLookupsGet } from "../api/generated/platform/sdk.gen";

export type Named = { id: string; label: string };

export type Lookups = {
  tags: Named[];
  departments: Named[];
  /** Why the lookups could not load; pickers then offer nothing, and ids show as unknown. */
  error?: string;
  loading: boolean;
  tagLabel: (id: string) => string;
  departmentLabel: (id: string) => string;
  /** Reads the names again, for example after a department was added (024). */
  reload: () => void;
};

/**
 * Active tags (as `Category: Tag`) and departments of the tenant, from the platform lookups
 * (003 plan A6). Forms stores ids only; these give them names.
 */
export function useLookups(): Lookups {
  const client = usePlatformClient();
  const [state, setState] = useState<{ tags: Named[]; departments: Named[]; error?: string; loading: boolean }>({
    tags: [],
    departments: [],
    loading: true,
  });
  const [tries, setTries] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    unwrap(lookupsApiPlatformLookupsGet({ client, signal: abort.signal, query: { kinds: "tags,departments" } }))
      .then((out) =>
        setState({
          tags: (out.tags ?? []).map((t) => ({ id: t.id, label: `${t.categoryName}: ${t.name}` })),
          departments: (out.departments ?? []).map((d) => ({ id: d.id, label: d.name })),
          loading: false,
        }),
      )
      .catch((err: unknown) => {
        if (!abort.signal.aborted) {
          setState({ tags: [], departments: [], loading: false, error: problemOf(err).message });
        }
      });
    return () => abort.abort();
  }, [client, tries]);
  return useMemo(() => {
    const tags = new Map(state.tags.map((t) => [t.id, t.label]));
    const departments = new Map(state.departments.map((d) => [d.id, d.label]));
    return {
      ...state,
      tagLabel: (id: string) => tags.get(id) ?? "Unknown tag",
      departmentLabel: (id: string) => departments.get(id) ?? "Unknown department",
      reload: () => setTries((n) => n + 1),
    };
  }, [state]);
}
