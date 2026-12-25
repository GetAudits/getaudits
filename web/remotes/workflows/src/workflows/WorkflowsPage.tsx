import { useCan } from "@getaudits/host-contract";
import { ArchiveSwitch, Button, ConfirmDialog, DataTable, EmptyState, ErrorPanel, FilterBar, PageHeader, RecordStatus, SearchBox, Switch, useToast, type Column } from "@getaudits/ui-kit";
import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useWorkflowsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import {
  archiveWorkflowApiWorkflowsWorkflowsWorkflowIdArchivePost,
  listWorkflowsApiWorkflowsWorkflowsGet,
  restoreWorkflowApiWorkflowsWorkflowsWorkflowIdRestorePost,
} from "../api/generated/workflows/sdk.gen";
import type { WorkflowOut } from "../api/generated/workflows/types.gen";
import { WORKFLOWS } from "../features";
import { nameMap, names, usePicks } from "../shared/picks";
import { When } from "../shared/When";
import { describeConditions, type Kind } from "./model";

export type WorkflowsPageProps = { root: string; archived?: boolean };

const SIZE = 20;

/** Workflows list (FR-009-01): audits or actions, active or archived, search, archive and restore. */
export function WorkflowsPage({ root, archived = false }: WorkflowsPageProps) {
  const navigate = useNavigate();
  const client = useWorkflowsClient();
  const toast = useToast();
  const canCreate = useCan(WORKFLOWS.create);
  const canEdit = useCan(WORKFLOWS.edit);
  const canArchive = useCan(WORKFLOWS.archive);
  const { picks } = usePicks(true);
  const [kind, setKind] = useState<Kind>("audit");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [size, setSize] = useState(SIZE);
  const [data, setData] = useState<{ items: WorkflowOut[]; total: number } | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [version, setVersion] = useState(0);
  const [confirm, setConfirm] = useState<WorkflowOut | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(
      listWorkflowsApiWorkflowsWorkflowsGet({
        client,
        signal: controller.signal,
        query: { kind, status: archived ? "archived" : "active", page, size, search: search.trim() || undefined },
      }),
    ).then(
      (res) => setData({ items: res.items, total: res.total }),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, kind, archived, page, size, search, version]);

  const companies = useMemo(() => nameMap(picks?.companies), [picks]);
  const locations = useMemo(() => nameMap(picks?.locations), [picks]);
  const checklists = useMemo(() => nameMap(picks?.checklists), [picks]);

  function scopeText(w: WorkflowOut): string {
    const parts: string[] = [];
    if (w.companyIds.length) parts.push(`Companies: ${names(w.companyIds, companies, "All")}`);
    if (w.locationIds.length) parts.push(`Locations: ${names(w.locationIds, locations, "All")}`);
    if (w.checklistIds.length) {
      parts.push(picks?.checklists === null ? `${w.checklistIds.length} checklists` : `Checklists: ${names(w.checklistIds, checklists, "All")}`);
    }
    if (w.departmentIds.length) parts.push(`${w.departmentIds.length} departments`);
    return parts.length ? parts.join("; ") : "Everything";
  }

  const columns: Column<WorkflowOut>[] = [
    { key: "name", header: "Name", render: (w) => (canEdit && !archived ? <Link to={`${root}${w.id}/edit`}>{w.name}</Link> : w.name) },
    { key: "scope", header: "Applies to", render: scopeText },
    { key: "conditions", header: "Used when", render: describeConditions },
    { key: "levels", header: "Levels", render: (w) => String(w.levels.length), align: "end" },
    { key: "pending", header: "Waiting now", render: (w) => String(w.pendingCount), align: "end" },
    { key: "updated", header: "Last changed", render: (w) => <>{w.updatedByName ? `${w.updatedByName}, ` : ""}<When value={w.updatedAt} /></> },
    { key: "status", header: "Status", render: () => <RecordStatus archived={archived} /> },
  ];

  async function toggleArchive(w: WorkflowOut) {
    setBusy(true);
    try {
      if (archived) await unwrap(restoreWorkflowApiWorkflowsWorkflowsWorkflowIdRestorePost({ client, path: { workflow_id: w.id } }));
      else await unwrap(archiveWorkflowApiWorkflowsWorkflowsWorkflowIdArchivePost({ client, path: { workflow_id: w.id } }));
      toast.show({ tone: "success", message: `${w.name} ${archived ? "restored" : "archived"}` });
      setConfirm(null);
      setVersion((n) => n + 1);
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  }

  const noun = kind === "audit" ? "audit workflows" : "action workflows";
  return (
    <section className="ga-workflows">
      <PageHeader
        title="Approval workflows"
        description="Who has to approve an audit or an action, and in what order."
        actions={
          <>
            <Link className="ga-button ga-button--secondary" to={`${root}approvals`}>Pending approvals</Link>
            {canCreate ? <Link className="ga-button ga-button--primary ga-button--add" to={`${root}new?kind=${kind}`}>Add workflow</Link> : null}
          </>
        }
      />
        {error ? (
          <ErrorPanel title={`Could not load ${noun}`} message={error.message} code={error.code} onRetry={() => setVersion((n) => n + 1)} />
        ) : (
          <DataTable
            caption={archived ? `Archived ${noun}` : noun.charAt(0).toUpperCase() + noun.slice(1)}
            columns={columns}
            rows={data?.items ?? []}
            getRowId={(w) => w.id}
            page={page}
            size={size}
            total={data?.total ?? 0}
            loading={data === null}
            onChange={(q) => {
              setPage(q.page);
              setSize(q.size);
            }}
            filters={
              <FilterBar
                resultCount={data?.total}
                resultLabel={(n) => `${n} ${n === 1 ? "workflow" : "workflows"}`}
                search={
                  <SearchBox
                    key={`${kind}-${archived}`}
                    label={`Search ${noun}`}
                    defaultValue={search}
                    onSearch={(v) => {
                      setSearch(v);
                      setPage(1);
                    }}
                  />
                }
              >
                <Switch
                  label="For"
                  options={[
                    { value: "audit", label: "Audits" },
                    { value: "action", label: "Actions" },
                  ]}
                  value={kind}
                  onChange={(k) => {
                    setKind(k);
                    setPage(1);
                  }}
                />
                <ArchiveSwitch
                  archived={archived}
                  onChange={(next) => {
                    setPage(1);
                    void navigate(next ? `${root}archived` : root);
                  }}
                />
              </FilterBar>
            }
            emptyState={
              <EmptyState
                title={search.trim() ? `No ${noun} match your search` : archived ? `No archived ${noun}` : `No ${noun} yet`}
                description={search.trim() ? "Try other words." : archived ? "Archived workflows start no approvals. Restore one to use it again." : `Without one, submitted ${kind}s need no approval.`}
              />
            }
            rowActions={
              canArchive || (canEdit && !archived)
                ? (w) => (
                    <>
                      {canEdit && !archived ? (
                        <Button size="sm" aria-label={`Edit ${w.name}`} onClick={() => void navigate(`${root}${w.id}/edit`)}>
                          Edit
                        </Button>
                      ) : null}
                      {canArchive ? (
                        <Button size="sm" aria-label={`${archived ? "Restore" : "Archive"} ${w.name}`} onClick={() => setConfirm(w)}>
                          {archived ? "Restore" : "Archive"}
                        </Button>
                      ) : null}
                    </>
                  )
                : undefined
            }
          />
        )}
      {confirm ? (
        <ConfirmDialog
          open
          title={archived ? `Restore ${confirm.name}?` : `Archive ${confirm.name}?`}
          message={
            archived
              ? "It starts approvals again for new submissions that match it."
              : "It starts no new approvals. Approvals already pending carry on to the end."
          }
          confirmLabel={archived ? "Restore" : "Archive"}
          busy={busy}
          onConfirm={() => void toggleArchive(confirm)}
          onCancel={() => setConfirm(null)}
        />
      ) : null}
    </section>
  );
}
