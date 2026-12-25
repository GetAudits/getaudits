import { useCan, useHost } from "@getaudits/host-contract";
import {
  ArchiveSwitch,
  Button,
  DataTable,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  FilterBar,
  PageHeader,
  SearchBox,
  Status,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { useNavigate } from "react-router";
import { useFormsClient } from "../api/client";
import { ACTIONS } from "../features";
import { ChecklistDetailsDialog } from "../library/ChecklistDetailsDialog";
import {
  createChecklist,
  DEFAULT_QUERY,
  listChecklists,
  STATUS_LABEL,
  updateChecklist,
  type ChecklistOut,
  type ChecklistQuery,
} from "../library/checklistsApi";
import { LOCAL_ZONE } from "../library/format";
import { useLookups } from "../shared/useLookups";
import { usePagedList } from "../shared/usePagedList";

const QUERY: ChecklistQuery = { ...DEFAULT_QUERY, size: 25, sort: "name" };

type Editing = { checklist?: ChecklistOut } | null;

/**
 * Checklists: the details of every checklist in a table, with create and Edit details
 * (FR-003-03). Content is edited in the builder.
 */
export function ChecklistsPage({ builderPath }: { builderPath: (id: string) => string }) {
  const client = useFormsClient();
  const { session } = useHost();
  const toast = useToast();
  const navigate = useNavigate();
  const lookups = useLookups();
  const canCreate = useCan(ACTIONS.create);
  const canEdit = useCan(ACTIONS.edit);
  const load = useCallback(
    (q: ChecklistQuery, signal: AbortSignal) => listChecklists(client, q, session.userId, signal),
    [client, session.userId],
  );
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(QUERY, load);
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);

  const columns: Column<ChecklistOut>[] = [
    { key: "name", header: "Name", render: (c) => c.name },
    { key: "departments", header: "Departments", render: (c) => c.departmentIds.map(lookups.departmentLabel).join(", ") },
    { key: "tags", header: "Tags", render: (c) => c.tagIds.map(lookups.tagLabel).join(", ") },
    { key: "owner", header: "Owner", render: (c) => c.ownerName },
    { key: "updated", header: "Last updated", render: (c) => <DateTimeText value={c.updatedAt} timeZone={LOCAL_ZONE} /> },
    { key: "status", header: "Status", render: (c) => (c.archived ? <Status>Archived</Status> : <Status tone={c.status === "published" ? "ok" : "wait"}>{STATUS_LABEL[c.status]}</Status>) },
  ];

  return (
    <>
      <PageHeader
        title="Checklists"
        description="Who owns each checklist, and where it is used."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
              New checklist
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load checklists" message={error.message} code={error.code} onRetry={reload} />
      ) : (
        <DataTable
          caption="Checklists"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(c) => c.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No checklists found" description="Change the filters or add a checklist." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "checklist" : "checklists"}`}
              activeCount={[query.search, query.archived].filter(Boolean).length}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox key={`search-${filterKey}`} label="Search checklists" onSearch={(search) => filter({ search })} />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
            </FilterBar>
          }
          rowActions={(c) => (
            <>
              {!c.archived ? (
                <Button size="sm" aria-label={`Open ${c.name}`} onClick={() => navigate(builderPath(c.id))}>
                  Open
                </Button>
              ) : null}
              {canEdit && !c.archived ? (
                <Button size="sm" aria-label={`Edit details of ${c.name}`} onClick={() => setEditing({ checklist: c })}>
                  Edit details
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {editing ? (
        <ChecklistDetailsDialog
          checklist={editing.checklist}
          lookups={lookups}
          submitLabel={editing.checklist ? "Save changes" : "Create and open"}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            if (editing.checklist) {
              await updateChecklist(client, editing.checklist.id, body);
              toast.show({ message: "Details saved", tone: "success" });
              setEditing(null);
              reload();
            } else {
              const made = await createChecklist(client, body);
              setEditing(null);
              navigate(builderPath(made.id));
            }
          }}
        />
      ) : null}
    </>
  );
}
