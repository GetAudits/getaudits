import { useEffect, useMemo, useState } from "react";
import { usePlatformClient } from "../api/client";
import { unwrap } from "../api/errors";
import { lookupsApiPlatformLookupsGet } from "../api/generated/platform";

export type Lookups = {
  department: (id: string) => string;
  tag: (id: string) => string;
};

/** Department and tag names from the platform. Without them the filters say "Unknown". */
export function useLookups(): Lookups {
  const client = usePlatformClient();
  const [names, setNames] = useState<{ departments: Map<string, string>; tags: Map<string, string> }>({
    departments: new Map(),
    tags: new Map(),
  });
  useEffect(() => {
    const abort = new AbortController();
    unwrap(lookupsApiPlatformLookupsGet({ client, signal: abort.signal, query: { kinds: "tags,departments" } })).then(
      (out) =>
        setNames({
          departments: new Map((out.departments ?? []).map((d) => [d.id, d.name])),
          tags: new Map((out.tags ?? []).map((t) => [t.id, t.name])),
        }),
      () => {
        // Names are a nicety: the filters still work by id.
      },
    );
    return () => abort.abort();
  }, [client]);
  return useMemo(
    () => ({
      department: (id: string) => names.departments.get(id) ?? "Unknown department",
      tag: (id: string) => names.tags.get(id) ?? "Unknown tag",
    }),
    [names],
  );
}
