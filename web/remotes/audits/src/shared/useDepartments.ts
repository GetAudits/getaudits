import { useEffect, useMemo, useState } from "react";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { lookupsApiPlatformLookupsGet } from "../api/generated/platform/sdk.gen";

export type Departments = { label: (id: string) => string; list: { id: string; name: string }[] };

/**
 * Department names from the platform lookups (open to anyone with a session). Schedules store
 * department ids only, inside each checklist's resolved entry (004 plan A6).
 */
export function useDepartments(): Departments {
  const client = usePlatformClient();
  const [list, setList] = useState<{ id: string; name: string }[]>([]);
  useEffect(() => {
    const abort = new AbortController();
    unwrap(lookupsApiPlatformLookupsGet({ client, signal: abort.signal, query: { kinds: "departments" } })).then(
      (out) => setList((out.departments ?? []).map((d) => ({ id: d.id, name: d.name }))),
      () => {
        // Without names the filter shows "Unknown department" and still works.
      },
    );
    return () => abort.abort();
  }, [client]);
  return useMemo(() => {
    const names = new Map(list.map((d) => [d.id, d.name]));
    return { list, label: (id: string) => names.get(id) ?? "Unknown department" };
  }, [list]);
}
