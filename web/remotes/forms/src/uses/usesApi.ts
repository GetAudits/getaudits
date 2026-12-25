import { useCallback, useEffect, useState } from "react";
import { useUsesClient, type FormsClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import type { ChecklistUses as ActionUses } from "../api/generated/uses/actions/types.gen";
import type { ChecklistUses as AuditUses } from "../api/generated/uses/audits/types.gen";
import type { ChecklistUses as NotificationUses } from "../api/generated/uses/notifications/types.gen";
import type { ChecklistUses as ScheduleUses } from "../api/generated/uses/schedules/types.gen";
import type { ChecklistUses as WorkflowUses } from "../api/generated/uses/workflows/types.gen";

type Services = { schedules: ScheduleUses; audits: AuditUses; workflows: WorkflowUses; notifications: NotificationUses; actions: ActionUses };
export type UseKind = keyof Services;
export const KINDS: UseKind[] = ["schedules", "audits", "workflows", "notifications", "actions"];

/** One service's answer: still on its way, given, or failed with the reason. */
export type Answer = { state: "loading" } | { state: "failed"; message: string } | ({ state: "ready" } & Services[UseKind]);
export type Answers = Record<UseKind, Answer>;

function ask<K extends UseKind>(client: FormsClient, kind: K, checklistId: string, signal: AbortSignal): Promise<Services[K]> {
  return unwrap(client.get<{ 200: Services[K] }>({ url: `/api/${kind}/checklist-uses/{checklist_id}`, path: { checklist_id: checklistId }, signal })) as Promise<Services[K]>;
}

const waiting = (): Answers => Object.fromEntries(KINDS.map((k) => [k, { state: "loading" }])) as Answers;

/** Where a checklist is used. Each service answers for itself, so one that fails does not hide the others. */
export function useUses(checklistId: string): { answers: Answers; retry: () => void } {
  const client = useUsesClient();
  const [answers, setAnswers] = useState<Answers>(waiting);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setAnswers(waiting());
    for (const kind of KINDS) {
      const put = (answer: Answer) => {
        if (!abort.signal.aborted) setAnswers((was) => ({ ...was, [kind]: answer }));
      };
      ask(client, kind, checklistId, abort.signal).then(
        (got) => put({ state: "ready", ...got }),
        (err: unknown) => put({ state: "failed", message: problemOf(err).message }),
      );
    }
    return () => abort.abort();
  }, [client, checklistId, attempt]);
  return { answers, retry: useCallback(() => setAttempt((n) => n + 1), []) };
}
