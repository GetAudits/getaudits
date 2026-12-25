import { useCan } from "@getaudits/host-contract";
import { DataTable, EmptyState, ErrorPanel, FilterBar, FilterSelect, PageHeader, Status, Tabs, type Column } from "@getaudits/ui-kit";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router";
import { useWorkflowsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { listApprovalsApiWorkflowsApprovalsGet } from "../api/generated/workflows/sdk.gen";
import type { ApprovalItem, Counts } from "../api/generated/workflows/types.gen";
import { WORKFLOWS } from "../features";
import { nameMap, names, usePicks } from "../shared/picks";
import { PicksProblem } from "../shared/PicksProblem";
import { When } from "../shared/When";
import { KIND_LABEL, waited } from "./time";

type Tab = "all" | "audit" | "action";
type Approver = "me" | "none" | "any";

const SIZE = 25;

/**
 * Pending approvals (FR-009-05): tabs All, Audits and Actions with counts, the Approver filter,
 * and how long each has waited at its level; overdue ones say so in words.
 */
export function PendingApprovalsPage({ root }: { root: string }) {
  const client = useWorkflowsClient();
  const canSetUp = useCan(WORKFLOWS.view);
  const { picks, error: picksError, retry: retryPicks } = usePicks(false);
  const [tab, setTab] = useState<Tab>("all");
  const [approver, setApprover] = useState<Approver>("me");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(SIZE);
  const [data, setData] = useState<{ items: ApprovalItem[]; total: number; counts: Counts } | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);
  const [now, setNow] = useState(() => new Date());

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    // The table shows it is busy while a new tab, filter or page loads (CodeAnt on #406).
    setLoading(true);
    unwrap(listApprovalsApiWorkflowsApprovalsGet({ client, signal: controller.signal, query: { tab, approver, page, pageSize: size } })).then(
      (res) => {
        setData(res);
        setNow(new Date());
        setLoading(false);
      },
      (err: unknown) => {
        if (isAbort(err)) return;
        setError(problemOf(err));
        setLoading(false);
      },
    );
    return () => controller.abort();
  }, [client, tab, approver, page, size, attempt]);

  const people = useMemo(() => nameMap(picks?.users), [picks]);
  const columns: Column<ApprovalItem>[] = [
    { key: "reference", header: "Record", render: (a) => <Link to={`${root}approvals/${a.id}`}>{a.reference || KIND_LABEL[a.kind]}</Link> },
    { key: "kind", header: "Type", render: (a) => KIND_LABEL[a.kind] ?? a.kind },
    { key: "workflow", header: "Workflow", render: (a) => a.workflowName },
    { key: "level", header: "Level", render: (a) => `${a.level} of ${a.levels}` },
    { key: "submittedBy", header: "Submitted by", render: (a) => a.submittedByName ?? "Unknown" },
    { key: "approvers", header: "Approvers", render: (a) => (a.youApprove ? `You${a.approverIds.length > 1 ? ` and ${a.approverIds.length - 1} more` : ""}` : names(a.approverIds, people, "Nobody")) },
    { key: "waiting", header: "Waiting", render: (a) => waited(a.levelStartedAt, now) },
    {
      key: "due",
      header: "Due",
      render: (a) => (
        <>
          <When value={a.dueAt} />{" "}
          {a.overdue ? <Status tone="bad">Overdue</Status> : null}
        </>
      ),
    },
  ];

  const counts = data?.counts;
  return (
    <section className="ga-workflows">
      <PageHeader
        title="Pending approvals"
        description="Audits and actions waiting for a decision. Open one to approve or reject it."
        actions={canSetUp ? <Link className="ga-button ga-button--secondary" to={root}>Approval workflows</Link> : undefined}
      />
      <Tabs
        label="Pending approvals"
        idPrefix="approvals"
        variant="segmented"
        tabs={[
          { key: "all", label: "All", count: counts?.all },
          { key: "audit", label: "Audits", count: counts?.audit },
          { key: "action", label: "Actions", count: counts?.action },
        ]}
        value={tab}
        onChange={(t) => {
          setTab(t);
          setPage(1);
        }}
      />
      <div id="approvals-panel" role="tabpanel" aria-labelledby={`approvals-tab-${tab}`}>
        {/* One alert at a time: the names matter only when the list itself loaded (CodeAnt on #408). */}
        {picksError && !error ? <PicksProblem error={picksError} onRetry={retryPicks} /> : null}
        {error ? (
          <ErrorPanel title="Could not load pending approvals" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
        ) : (
          <DataTable
            caption="Pending approvals"
            columns={columns}
            rows={data?.items ?? []}
            getRowId={(a) => a.id}
            page={page}
            size={size}
            total={data?.total ?? 0}
            loading={loading}
            onChange={(q) => {
              setPage(q.page);
              setSize(q.size);
            }}
            filters={
              <FilterBar resultCount={data?.total} resultLabel={(n) => `${n} waiting`}>
                <FilterSelect
                  id="approvals-approver"
                  label="Approver"
                  options={[
                    { value: "me", label: "Me" },
                    { value: "none", label: "Not me" },
                    { value: "any", label: "Anyone" },
                  ]}
                  value={approver}
                  onChange={(e) => {
                    setApprover(e.target.value as Approver);
                    setPage(1);
                  }}
                />
              </FilterBar>
            }
            emptyState={<EmptyState title={approver === "me" ? "Nothing is waiting for you" : "Nothing is waiting for approval"} description="Submitted audits and actions appear here when a workflow needs a decision." />}
          />
        )}
      </div>
    </section>
  );
}
