import { useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { checklistPicksApiPlatformChecklistPicksGet } from "../api/generated/platform/sdk.gen";
import type { Picks } from "./fields/WhenItFails";

/** People and roles a question may email when it fails (019 FR-019-05), loaded once per builder. */
export function useChecklistPicks(enabled: boolean): Picks {
  const client = usePlatformClient();
  const [picks, setPicks] = useState<Picks>({ users: [], roles: [], loading: true });
  useEffect(() => {
    if (!enabled) return;
    const abort = new AbortController();
    unwrap(checklistPicksApiPlatformChecklistPicksGet({ client, signal: abort.signal }))
      .then((out) =>
        setPicks({
          users: out.users.map((u) => ({ id: u.id, label: u.name })),
          roles: out.roles.map((r) => ({ id: r.id, label: r.name })),
          loading: false,
        }),
      )
      .catch((err: unknown) => {
        if (!abort.signal.aborted) setPicks({ users: [], roles: [], loading: false, error: problemOf(err).message });
      });
    return () => abort.abort();
  }, [client, enabled]);
  return picks;
}
