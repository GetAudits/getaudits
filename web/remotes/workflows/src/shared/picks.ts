import { useCallback, useEffect, useState } from "react";
import { useFormsClient, usePlatformClient, type FormsClient, type PlatformClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { publishedApiFormsPublishedGet } from "../api/generated/forms/sdk.gen";
import { workflowPicksApiPlatformWorkflowPicksGet } from "../api/generated/platform/sdk.gen";
import type { PickOption } from "@getaudits/ui-parts/pick-list";

export type Named = { id: string; name: string };

/** Everything the workflow editor chooses from, and the names the approval screens show. */
export type Picks = {
  companies: Named[];
  locations: (Named & { code: string; companyId: string; companyName: string })[];
  users: (Named & { email: string | null })[];
  roles: Named[];
  departments: Named[];
  /** Null when the caller may not read checklists, or when they were not asked for. */
  checklists: Named[] | null;
};

const PAGE = 100;
const MAX_PAGES = 20;

async function allChecklists(forms: FormsClient, signal: AbortSignal): Promise<Named[] | null> {
  const out: Named[] = [];
  try {
    for (let page = 1; page <= MAX_PAGES; page += 1) {
      const res = await unwrap(publishedApiFormsPublishedGet({ client: forms, signal, query: { page, size: PAGE } }));
      out.push(...res.items.map((c) => ({ id: c.checklistId, name: c.name })));
      if (out.length >= res.total || res.items.length < PAGE) break;
    }
    return out;
  } catch (err) {
    if (isAbort(err)) throw err;
    if (problemOf(err).status === 403) return null;
    throw err;
  }
}

export async function loadPicks(
  clients: { platform: PlatformClient; forms: FormsClient },
  withChecklists: boolean,
  signal: AbortSignal,
): Promise<Picks> {
  const [p, checklists] = await Promise.all([
    unwrap(workflowPicksApiPlatformWorkflowPicksGet({ client: clients.platform, signal })),
    withChecklists ? allChecklists(clients.forms, signal) : Promise.resolve(null),
  ]);
  return {
    companies: p.companies.map((c) => ({ id: c.id, name: c.name })),
    locations: p.locations.map((l) => ({ id: l.id, name: l.name, code: l.code, companyId: l.companyId, companyName: l.companyName })),
    users: p.users.map((u) => ({ id: u.id, name: u.name, email: u.email ?? null })),
    roles: p.roles,
    departments: p.departments,
    checklists,
  };
}

/** Loads the pick lists once per screen, with retry. Checklists only for the editor and list. */
export function usePicks(withChecklists: boolean): { picks: Picks | null; error: ApiProblem | null; retry: () => void } {
  const platform = usePlatformClient();
  const forms = useFormsClient();
  const [picks, setPicks] = useState<Picks | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    loadPicks({ platform, forms }, withChecklists, controller.signal).then(setPicks, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [platform, forms, attempt, withChecklists]);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { picks, error, retry };
}

export const asOptions = (items: Named[]): PickOption[] => items.map((i) => ({ id: i.id, label: i.name }));

/** Up to three names, then "and N more"; unknown ids read "No longer available". Without the
 * names (`known` null: still loading or failed) only the count shows, never a wrong
 * "No longer available" (CodeAnt on #406). */
export function names(ids: string[] | undefined, known: Map<string, string> | null, none: string): string {
  if (!ids || ids.length === 0) return none;
  if (!known) return `${ids.length} (names not loaded)`;
  const shown = ids.slice(0, 3).map((id) => known.get(id) ?? "No longer available");
  return ids.length > 3 ? `${shown.join(", ")} and ${ids.length - 3} more` : shown.join(", ");
}

export function nameMap(items: Named[] | null | undefined): Map<string, string> | null {
  return items ? new Map(items.map((i) => [i.id, i.name])) : null;
}
