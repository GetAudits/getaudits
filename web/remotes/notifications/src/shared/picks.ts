import { useCallback, useEffect, useState } from "react";
import { useFormsClient, usePlatformClient, type FormsClient, type PlatformClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { moduleVersionApiFormsVersionsVersionIdGet, publishedApiFormsPublishedGet } from "../api/generated/forms/sdk.gen";
import { notificationPicksApiPlatformNotificationPicksGet } from "../api/generated/platform/sdk.gen";
import type { PickOption } from "@getaudits/ui-parts/pick-list";

export type Named = { id: string; name: string };
export type Checklist = Named & { versionId: string };

/** Everything the rule, custom notification and broadcast editors choose from. */
export type Picks = {
  companies: Named[];
  locations: (Named & { code: string; companyName: string })[];
  users: (Named & { email: string | null })[];
  roles: Named[];
  levels: Named[];
  departments: Named[];
  /** Null when the caller may not read checklists; they are then shown by id only. */
  checklists: Checklist[] | null;
};

const PAGE = 100;
const MAX_PAGES = 20;

async function allChecklists(forms: FormsClient, signal: AbortSignal): Promise<Checklist[] | null> {
  const out: Checklist[] = [];
  try {
    for (let page = 1; page <= MAX_PAGES; page += 1) {
      const res = await unwrap(publishedApiFormsPublishedGet({ client: forms, signal, query: { page, size: PAGE } }));
      out.push(...res.items.map((c) => ({ id: c.checklistId, name: c.name, versionId: c.versionId })));
      if (out.length >= res.total || res.items.length < PAGE) break;
    }
    return out;
  } catch (err) {
    if (isAbort(err)) throw err;
    if (problemOf(err).status === 403) return null;
    throw err;
  }
}

export async function loadPicks(clients: { platform: PlatformClient; forms: FormsClient }, signal: AbortSignal): Promise<Picks> {
  const [p, checklists] = await Promise.all([
    unwrap(notificationPicksApiPlatformNotificationPicksGet({ client: clients.platform, signal })),
    allChecklists(clients.forms, signal),
  ]);
  return {
    companies: p.companies.map((c) => ({ id: c.id, name: c.name })),
    locations: p.locations.map((l) => ({ id: l.id, name: l.name, code: l.code, companyName: l.companyName })),
    users: p.users.map((u) => ({ id: u.id, name: u.name, email: u.email ?? null })),
    roles: p.roles,
    levels: p.levels,
    departments: p.departments,
    checklists,
  };
}

/** Loads the pick lists once per screen, with retry. */
export function usePicks(enabled = true): { picks: Picks | null; error: ApiProblem | null; retry: () => void } {
  const platform = usePlatformClient();
  const forms = useFormsClient();
  const [picks, setPicks] = useState<Picks | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    if (!enabled) return;
    const controller = new AbortController();
    setError(null);
    loadPicks({ platform, forms }, controller.signal).then(setPicks, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [platform, forms, attempt, enabled]);
  const retry = useCallback(() => setAttempt((n) => n + 1), []);
  return { picks, error, retry };
}

/** Choice questions of a checklist's published version: the ones an answer can fail. */
export type QuestionPick = { id: string; text: string };

type RawQuestion = { id?: unknown; text?: unknown; options?: unknown };
type RawSection = { questions?: RawQuestion[]; subsections?: RawSection[] };
type RawContent = { pages?: { sections?: RawSection[] }[] };

export function failableQuestions(content: unknown): QuestionPick[] {
  const out: QuestionPick[] = [];
  const take = (qs: RawQuestion[] | undefined) => {
    for (const q of qs ?? []) {
      if (typeof q.id !== "string" || !Array.isArray(q.options)) continue;
      const fails = (q.options as { failed?: unknown }[]).some((o) => o?.failed === true);
      if (fails) out.push({ id: q.id, text: typeof q.text === "string" && q.text.trim() ? q.text : "Untitled question" });
    }
  };
  for (const page of (content as RawContent | null)?.pages ?? []) {
    for (const s of page.sections ?? []) {
      take(s.questions);
      for (const sub of s.subsections ?? []) take(sub.questions);
    }
  }
  return out;
}

export async function loadQuestions(forms: FormsClient, versionId: string, signal: AbortSignal): Promise<QuestionPick[]> {
  const v = await unwrap(moduleVersionApiFormsVersionsVersionIdGet({ client: forms, signal, path: { version_id: versionId } }));
  return failableQuestions(v.content);
}

export const asOptions = (items: Named[]): PickOption[] => items.map((i) => ({ id: i.id, label: i.name }));

/** Up to three names, then "and N more"; unknown ids read "No longer available". */
export function names(ids: string[] | undefined, known: Map<string, string>, none: string): string {
  if (!ids || ids.length === 0) return none;
  const shown = ids.slice(0, 3).map((id) => known.get(id) ?? "No longer available");
  return ids.length > 3 ? `${shown.join(", ")} and ${ids.length - 3} more` : shown.join(", ");
}

export function nameMap(items: Named[] | null | undefined): Map<string, string> {
  return new Map((items ?? []).map((i) => [i.id, i.name]));
}
