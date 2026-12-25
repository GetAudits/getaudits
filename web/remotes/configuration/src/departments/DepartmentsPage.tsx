import { useCan } from "@getaudits/host-contract";
import {
  ArchiveSwitch,
  Button,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterSelect,
  Icon,
  PageHeader,
  RecordStatus,
  SearchBox,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import { usePagedList } from "../shared/usePagedList";
import { useTagOptions } from "../shared/useTagOptions";
import { DepartmentChecklistsDialog } from "./DepartmentChecklistsDialog";
import { DepartmentFormDialog } from "./DepartmentFormDialog";
import {
  createDepartment,
  DEFAULT_DEPARTMENT_QUERY,
  listDepartments,
  setDepartmentArchived,
  updateDepartment,
  type DepartmentOut,
  type DepartmentQuery,
} from "./departmentsApi";

const COLUMNS: Column<DepartmentOut>[] = [
  {
    key: "name",
    header: "Department",
    render: (d) => (
      <>
        <Icon name={d.icon} label={d.icon} /> {d.name}
      </>
    ),
  },
  { key: "tags", header: "Tags", render: (d) => d.tags.join(", ") },
  { key: "status", header: "Status", render: (d) => <RecordStatus archived={d.status !== 1} /> },
];

type Editing = { department?: DepartmentOut } | null;

/**
 * Departments list with search, tag filter and archived view; create, edit, archive, restore
 * (FR-002-30 to 32). A department's checklists open from its row (FR-002-31; plan A17).
 */
export function DepartmentsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const tagOptions = useTagOptions();
  const canCreate = useCan(ACTIONS.department.create);
  const canEdit = useCan(ACTIONS.department.edit);
  const canArchive = useCan(ACTIONS.department.archive);
  const canSeeChecklists = useCan(ACTIONS.checklist.view);
  const [viewing, setViewing] = useState<DepartmentOut | null>(null);
  const load = useCallback((q: DepartmentQuery, signal: AbortSignal) => listDepartments(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_DEPARTMENT_QUERY, load);
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<DepartmentOut | null>(null);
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

  const activeFilters = [query.search, query.tag, query.archived].filter(Boolean).length;
  return (
    <>
      <PageHeader
        title="Departments"
        description="Group checklists and people by the work they do."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
              Add department
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load departments" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Departments"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(d) => d.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No departments found" description="Change the filters or add a department." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "department" : "departments"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox key={`search-${filterKey}`} label="Search departments" onSearch={(search) => filter({ search })} />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
              <FilterSelect
                label="Tag"
                value={query.tag}
                placeholder="Any tag"
                options={tagOptions.options.map((t) => ({ value: t, label: t }))}
                onChange={(e) => filter({ tag: e.target.value })}
              />
            </FilterBar>
          }
          rowActions={(d) => (
            <>
              {canSeeChecklists ? (
                <Button size="sm" aria-label={`Checklists in ${d.name}`} onClick={() => setViewing(d)}>
                  Checklists
                </Button>
              ) : null}
              {canEdit && d.status === 1 ? (
                <Button size="sm" aria-label={`Edit ${d.name}`} onClick={() => setEditing({ department: d })}>
                  Edit
                </Button>
              ) : null}
              {canArchive && d.status === 1 ? (
                <Button size="sm" variant="danger" aria-label={`Archive ${d.name}`} onClick={() => setArchiving(d)}>
                  Archive
                </Button>
              ) : null}
              {canArchive && d.status === 2 ? (
                <Button
                  size="sm"
                  aria-label={`Restore ${d.name}`}
                  onClick={() => void act(() => setDepartmentArchived(client, d.id, false), "Department restored")}
                >
                  Restore
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {viewing ? <DepartmentChecklistsDialog department={viewing} onClose={() => setViewing(null)} /> : null}
      {editing ? (
        <DepartmentFormDialog
          department={editing.department}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            if (editing.department) await updateDepartment(client, editing.department.id, body);
            else await createDepartment(client, body);
            toast.show({ message: editing.department ? "Department updated" : "Department created", tone: "success" });
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive department?"
        message={
          archiving
            ? `${archiving.name} stays in history and analytics but can no longer be chosen or given new tags. You can restore it later.`
            : ""
        }
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => setDepartmentArchived(client, archiving.id, true), "Department archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}
