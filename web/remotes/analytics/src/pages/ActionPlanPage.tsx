import { useHost } from "@getaudits/host-contract";
import { Button, DataTable, DateTimeText, EmptyState, ErrorPanel, Status, Switch, useToast, type Column } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { analyticsFetch } from "../api/client";
import type { ActionPlanOut, ActionRow } from "../api/generated/analytics/types.gen";
import { MultiPick } from "../filters/FilterPanel";
import { useFilters, useOptions } from "../filters/useFilters";
import { AnalyticsPage } from "../shared/AnalyticsPage";
import { day } from "../shared/format";
import { useChoiceParam, useListParam, useTableParams } from "../shared/pageParams";
import { Stat } from "../shared/Stat";
import { useResource } from "../shared/useResource";

const SHOW = ["all", "overdue", "due_week", "open", "closed"] as const;
const SHOW_LABELS: Record<(typeof SHOW)[number], string> = {
  all: "All",
  overdue: "Overdue",
  due_week: "Due this week",
  open: "Open",
  closed: "Closed",
};
const STATUS_LABELS: Record<string, string> = {
  open: "Open",
  in_progress: "In progress",
  submitted: "Submitted",
  rejected: "Rejected",
  closed: "Closed",
};
const STATUS_TONES: Record<string, "run" | "ok" | "bad" | "quiet"> = { open: "run", in_progress: "run", submitted: "run", rejected: "bad", closed: "ok" };
const SIZES = [25, 50, 100] as const;

type Outcome = { number: string; sent: boolean; reason?: string };

const delayed = (days: number) => `${days} ${days === 1 ? "day" : "days"} late`;

/** Why the actions service refused a reminder, in words (FR-007-17). */
async function remindOne(fetcher: (path: string, init: RequestInit) => Promise<Response>, row: ActionRow): Promise<Outcome> {
  try {
    const res = await fetcher(`/api/actions/actions/${row.actionId}/remind`, { method: "POST" });
    if (res.ok) return { number: row.number, sent: true };
    let message = "It could not be sent";
    try {
      const body = (await res.json()) as { error?: { message?: string } };
      if (body.error?.message) message = body.error.message;
    } catch {
      // keep the general reason
    }
    return { number: row.number, sent: false, reason: message };
  } catch {
    return { number: row.number, sent: false, reason: "Could not reach the server" };
  }
}

/** Actions for the filters with counts, Delayed by and Resend email (FR-007-15 to 17). */
export function ActionPlanPage() {
  const { apiClient } = useHost();
  const toast = useToast();
  const { query } = useFilters();
  const options = useOptions();
  const [show, setShow] = useChoiceParam("show", SHOW, "all");
  const [assignees, setAssignees] = useListParam("assignee");
  const [priorities, setPriorities] = useListParam("priority");
  const [table, setTable] = useTableParams([], SIZES);
  const [selected, setSelected] = useState<string[]>([]);
  const [sending, setSending] = useState(false);
  const [outcomes, setOutcomes] = useState<Outcome[] | null>(null);

  const params = new URLSearchParams(query({ show, page: String(table.page), size: String(table.size) }).replace(/^\?/, ""));
  for (const a of assignees) params.append("assignee", a);
  for (const p of priorities) params.append("priority", p);
  const q = `?${params.toString()}`;
  const result = useResource((signal) => analyticsFetch<ActionPlanOut>(apiClient, "/actions", { query: q, signal }), q);
  const d = result.data;
  const rows = d?.items ?? [];
  // A selection belongs to the rows on screen: a new page or filter starts empty, so the count
  // on Resend email is always what will be sent (CodeAnt review, PR #368).
  useEffect(() => setSelected([]), [q]);

  async function resend() {
    const chosen = rows.filter((r) => selected.includes(r.actionId));
    setSending(true);
    const done: Outcome[] = [];
    for (const row of chosen) done.push(await remindOne((path, init) => apiClient.fetch(path, init), row));
    setSending(false);
    setOutcomes(done);
    setSelected([]);
    const sent = done.filter((o) => o.sent).length;
    toast.show({ message: `${sent} of ${done.length} reminders sent.`, tone: sent === done.length ? "success" : "info" });
  }

  async function copyLink(row: ActionRow) {
    const url = new URL(`/actions/${row.actionId}`, window.location.origin).toString();
    try {
      await navigator.clipboard.writeText(url);
      toast.show({ message: `Link to ${row.number} copied.` });
    } catch {
      toast.show({ tone: "error", message: "The link could not be copied." });
    }
  }

  const toggle = (id: string) => setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : [...s, id]));
  const columns: Column<ActionRow>[] = [
    {
      key: "title",
      header: "Action",
      render: (r) => (
        <>
          <input
            type="checkbox"
            className="an-check"
            aria-label={`Select ${r.number}`}
            checked={selected.includes(r.actionId)}
            onChange={() => toggle(r.actionId)}
          />
          <Link className="an-name" to={`/actions/${r.actionId}`} aria-label={`${r.number}: ${r.title ?? "Action"}`}>
            {r.title ?? r.number}
          </Link>
          <span className="ga-sub">
            {[r.title ? r.number : null, r.auditDate ? `audited ${day(r.auditDate)}` : null].filter(Boolean).join(", ")}
          </span>
        </>
      ),
    },
    { key: "locationName", header: "Location", render: (r) => r.locationName ?? "" },
    { key: "assignees", header: "Assignees", render: (r) => r.assignees.join(", ") },
    { key: "priority", header: "Priority", render: (r) => r.priority ?? "" },
    {
      key: "dueAt",
      header: "Due",
      render: (r) => (
        <>
          {r.dueAt ? <DateTimeText value={r.dueAt} timeZone={r.timeZone ?? "UTC"} /> : ""}
          {r.delayedBy ? <strong className="ga-sub an-overdue">{delayed(r.delayedBy)}</strong> : null}
          {r.requestedDueAt ? (
            <span className="ga-sub">
              Asked for <DateTimeText value={r.requestedDueAt} timeZone={r.timeZone ?? "UTC"} />
            </span>
          ) : null}
        </>
      ),
    },
    { key: "status", header: "Status", render: (r) => <Status tone={STATUS_TONES[r.status]}>{STATUS_LABELS[r.status] ?? r.status}</Status> },
  ];
  const counts = d?.counts;

  return (
    <AnalyticsPage
      title="Action plan"
      description="Actions raised for the chosen filters."
      actions={
        <Button onClick={resend} loading={sending} disabled={selected.length === 0}>
          Resend email{selected.length ? ` (${selected.length})` : ""}
        </Button>
      }
    >
      {counts ? (
        <div className="an-stats">
          <Stat label="Open" value={counts.open} change={`${counts.overdue} overdue`} />
          <Stat label="In progress" value={counts.inProgress} />
          <Stat label="Submitted" value={counts.submitted} change="Waiting for a check" />
          <Stat label="Rejected" value={counts.rejected} />
          <Stat
            label="Closed"
            value={counts.closed}
            change={typeof counts.averageDaysToClose === "number" ? `In ${counts.averageDaysToClose} days on average` : undefined}
          />
        </div>
      ) : null}
      <div className="an-toolbar">
        <Switch label="Show only" options={SHOW.map((s) => ({ value: s, label: SHOW_LABELS[s] }))} value={show} onChange={setShow} />
        <MultiPick label="Assignee" choices={options.data?.assignees ?? []} chosen={assignees} onChange={setAssignees} />
        <MultiPick
          label="Priority"
          choices={(options.data?.priorities ?? []).map((p) => ({ id: p, name: p }))}
          chosen={priorities}
          onChange={setPriorities}
        />
      </div>
      {outcomes ? (
        <div role="status" className="an-outcomes">
          <p>
            {outcomes.filter((o) => o.sent).length ? `Sent: ${outcomes.filter((o) => o.sent).map((o) => o.number).join(", ")}.` : "No reminders were sent."}
          </p>
          {outcomes.some((o) => !o.sent) ? (
            <ul>
              {outcomes
                .filter((o) => !o.sent)
                .map((o) => (
                  <li key={o.number}>
                    Skipped {o.number}: {o.reason}.
                  </li>
                ))}
            </ul>
          ) : null}
        </div>
      ) : null}
      {result.status === "error" && !d ? (
        <ErrorPanel title="The action plan could not be loaded" message={result.message} onRetry={result.reload} />
      ) : (
        <DataTable
          caption="Actions"
          columns={columns}
          rows={rows}
          getRowId={(r) => r.actionId}
          page={d?.page ?? table.page}
          size={d?.size ?? table.size}
          total={d?.total ?? 0}
          sizeOptions={[...SIZES]}
          onChange={(next) => setTable({ page: next.page, size: next.size, sort: null })}
          loading={result.status === "loading"}
          emptyState={<EmptyState title="No actions for these filters" />}
          rowActions={(r) => (
            <span className="an-row-links">
              {r.auditId ? <Link to={`/reports/${r.auditId}`}>Report</Link> : null}
              <Button size="sm" variant="ghost" onClick={() => copyLink(r)} aria-label={`Copy link to ${r.number}`}>
                Copy link
              </Button>
            </span>
          )}
        />
      )}
    </AnalyticsPage>
  );
}
