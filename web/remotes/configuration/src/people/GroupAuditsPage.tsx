import { useCan } from "@getaudits/host-contract";
import {
  ArchiveSwitch,
  Button,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorPanel,
  FilterBar,
  PageHeader,
  RecordStatus,
  SearchBox,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import { usePagedList } from "../shared/usePagedList";
import { GroupAuditFormDialog } from "./GroupAuditFormDialog";
import {
  createGroup,
  DEFAULT_LIST_QUERY,
  listGroups,
  locationsText,
  setGroupArchived,
  updateGroup,
  useAuditsClient,
  type GroupAuditOut,
  type ListQuery,
} from "./peopleApi";

const COLUMNS: Column<GroupAuditOut>[] = [
  { key: "name", header: "Group audit", render: (p) => p.name },
  {
    key: "checklists",
    header: "Checklists",
    render: (p) => p.checklists.map((c) => (c.available ? c.name : `${c.name} (not available)`)).join(", "),
  },
  { key: "locations", header: "Locations", render: (p) => locationsText(p.locationIds) },
  { key: "status", header: "Status", render: (p) => <RecordStatus archived={p.archived} /> },
];

type Editing = { group?: GroupAuditOut } | null;

/**
 * Group audits: named, ordered sets of published checklists started together at a location,
 * one audit each, linked by a group reference (FR-009-27, FR-009-28).
 */
export function GroupAuditsPage() {
  const client = useAuditsClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.groupAudit.create);
  const canEdit = useCan(ACTIONS.groupAudit.edit);
  const canArchive = useCan(ACTIONS.groupAudit.archive);
  const load = useCallback((q: ListQuery, signal: AbortSignal) => listGroups(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_LIST_QUERY, load);
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<GroupAuditOut | null>(null);
  const [busy, setBusy] = useState(false);

  async function act(run: () => Promise<unknown>, message: string): Promise<void> {
    try {
      await run();
      toast.show({ message, tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
  }

  const activeFilters = [query.search, query.archived].filter(Boolean).length;
  return (
    <>
      <PageHeader
        title="Group audits"
        description="Checklists done together in one visit, with one combined report."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
              Add group audit
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load group audits" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Group audits"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(p) => p.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No group audits found" description="Change the filters or add a group audit." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "group audit" : "group audits"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox key={`search-${filterKey}`} label="Search group audits" onSearch={(search) => filter({ search })} />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
            </FilterBar>
          }
          rowActions={(p) => (
            <>
              {canEdit && !p.archived ? (
                <Button size="sm" aria-label={`Edit ${p.name}`} onClick={() => setEditing({ group: p })}>
                  Edit
                </Button>
              ) : null}
              {canArchive && !p.archived ? (
                <Button size="sm" variant="danger" aria-label={`Archive ${p.name}`} onClick={() => setArchiving(p)}>
                  Archive
                </Button>
              ) : null}
              {canArchive && p.archived ? (
                <Button
                  size="sm"
                  aria-label={`Restore ${p.name}`}
                  onClick={() => void act(() => setGroupArchived(client, p.id, false), "Group audit restored")}
                >
                  Restore
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {editing ? (
        <GroupAuditFormDialog
          group={editing.group}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            if (editing.group) await updateGroup(client, editing.group.id, body);
            else await createGroup(client, body);
            toast.show({ message: editing.group ? "Group audit updated" : "Group audit created", tone: "success" });
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive group audit?"
        message={
          archiving
            ? `${archiving.name} can no longer be started. Audits already started from it keep their group. You can restore it later.`
            : ""
        }
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => setGroupArchived(client, archiving.id, true), "Group audit archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}
