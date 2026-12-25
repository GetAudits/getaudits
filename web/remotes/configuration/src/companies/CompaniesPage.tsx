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
import { usePlatformClient } from "../api/client";
import { usePagedList } from "../shared/usePagedList";
import { ACTIONS } from "../features";
import {
  archiveCompany,
  COMPANY_STATUS,
  createCompany,
  DEFAULT_COMPANY_QUERY,
  listCompanies,
  updateCompany,
  type CompanyIn,
  type CompanyOut,
  type CompanyQuery,
} from "./companiesApi";
import { CompanyFormDialog } from "./CompanyFormDialog";

type Editing = { mode: "create" } | { mode: "edit"; company: CompanyOut } | null;

const COLUMNS: Column<CompanyOut>[] = [
  {
    key: "name",
    header: "Company",
    render: (c) => (
      <>
        {c.name}
        {c.description ? <span className="ga-sub">{c.description}</span> : null}
      </>
    ),
  },
  { key: "code", header: "Code" },
  {
    key: "status",
    header: "Status",
    render: (c) => <RecordStatus archived={c.status === COMPANY_STATUS.archived} />,
  },
];

/**
 * Companies list with server paging and filters, plus create, edit and archive (FR-001-10).
 * Buttons show only with their action; the platform service checks the action again.
 */
export function CompaniesPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.company.create);
  const canEdit = useCan(ACTIONS.company.edit);
  const canArchive = useCan(ACTIONS.company.archive);

  const load = useCallback(
    (q: CompanyQuery, signal: AbortSignal) => listCompanies(client, q, signal),
    [client],
  );
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_COMPANY_QUERY, load);
  // Bumped by "Clear filters" so the uncontrolled search boxes start empty again.
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<CompanyOut | null>(null);
  const [archiveBusy, setArchiveBusy] = useState(false);

  async function save(body: CompanyIn): Promise<void> {
    if (editing?.mode === "edit") {
      await updateCompany(client, editing.company.id, body);
      toast.show({ message: "Company updated", tone: "success" });
    } else {
      await createCompany(client, body);
      toast.show({ message: "Company created", tone: "success" });
    }
    setEditing(null);
    reload();
  }

  async function confirmArchive(): Promise<void> {
    if (!archiving) return;
    setArchiveBusy(true);
    try {
      await archiveCompany(client, archiving.id);
      toast.show({ message: "Company archived", tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setArchiveBusy(false);
      setArchiving(null);
    }
  }

  const activeFilters = [query.search, query.code, query.archived].filter(Boolean).length;
  const showActions = canEdit || canArchive;

  return (
    <>
      <PageHeader
        title="Companies"
        description="The legal entities your locations belong to."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({ mode: "create" })}>
              Add company
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load companies" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Companies"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(c) => c.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No companies found" description="Change the filters or add a company." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "company" : "companies"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              moreCount={query.code ? 1 : 0}
              more={<SearchBox key={`code-${filterKey}`} label="Code" showLabel onSearch={(code) => filter({ code })} />}
              search={
                <SearchBox
                    key={`search-${filterKey}`}
                    label="Search companies"
                    placeholder="Search by name or code"
                    onSearch={(search) => filter({ search })}
                  />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
            </FilterBar>
          }
          rowActions={
            showActions
              ? (c) => (
                  <>
                    {canEdit ? (
                      <Button size="sm" aria-label={`Edit ${c.name}`} onClick={() => setEditing({ mode: "edit", company: c })}>
                        Edit
                      </Button>
                    ) : null}
                    {canArchive && c.status !== COMPANY_STATUS.archived ? (
                      <Button size="sm" variant="danger" aria-label={`Archive ${c.name}`} onClick={() => setArchiving(c)}>
                        Archive
                      </Button>
                    ) : null}
                  </>
                )
              : undefined
          }
        />
      )}
      {editing ? (
        <CompanyFormDialog
          company={editing.mode === "edit" ? editing.company : undefined}
          onClose={() => setEditing(null)}
          onSubmit={save}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive company?"
        message={
          archiving
            ? `${archiving.name} will be hidden from lists and pickers. Its history is kept and it can be found with "Show archived".`
            : ""
        }
        confirmLabel="Archive"
        tone="danger"
        busy={archiveBusy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => void confirmArchive()}
      />
    </>
  );
}
