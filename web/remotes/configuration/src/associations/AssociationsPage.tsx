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
  PageHeader,
  RecordStatus,
  SearchBox,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { DEFAULT_COMPANY_QUERY, listCompanies } from "../companies/companiesApi";
import { DEFAULT_CUSTOM_FIELD_QUERY, listCustomFields } from "../custom-fields/customFieldsApi";
import { ACTIONS } from "../features";
import { listChecklists, useFormsClient, type ChecklistOut } from "../shared/checklists";
import { usePagedList } from "../shared/usePagedList";
import { AssociationFormDialog } from "./AssociationFormDialog";
import {
  APPLIES_LABEL,
  APPLIES_TO,
  createAssociation,
  DEFAULT_ASSOCIATION_QUERY,
  listAssociations,
  setAssociationArchived,
  updateAssociation,
  type AppliesTo,
  type AssociationOut,
  type AssociationQuery,
} from "./associationsApi";

const names = (items: { name?: string; label?: string }[]) =>
  items.length ? items.map((i) => i.name ?? i.label).join(", ") : "None";

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

/** "2 checklists, 1 department, 1 tag": how the association picks its checklists. */
function checklistSummary(a: AssociationOut): string {
  const parts = [
    a.checklistIds.length ? plural(a.checklistIds.length, "checklist", "checklists") : "",
    a.checklistDepartmentIds.length ? plural(a.checklistDepartmentIds.length, "department", "departments") : "",
    a.checklistTagIds.length ? plural(a.checklistTagIds.length, "tag", "tags") : "",
  ].filter(Boolean);
  return parts.join(", ") || "None";
}

const COLUMNS: Column<AssociationOut>[] = [
  { key: "name", header: "Name", render: (a) => a.name },
  { key: "company", header: "Company", render: (a) => a.company?.name ?? "All companies" },
  { key: "locations", header: "Locations", render: (a) => names(a.locations) },
  { key: "checklists", header: "Checklists", render: (a) => checklistSummary(a) },
  { key: "appliesTo", header: "Applies to", render: (a) => APPLIES_LABEL[a.appliesTo] ?? a.appliesTo },
  { key: "customFields", header: "Custom fields", render: (a) => names(a.customFields) },
  { key: "status", header: "Status", render: (a) => <RecordStatus archived={a.status !== 1} /> },
];

type Option = { value: string; label: string };
type Editing = { association?: AssociationOut } | null;

/**
 * Associations with filters for name, company, custom field, scope and archived; create, edit,
 * archive and restore (FR-002-40 to 43). Associations add to each other: every one touching a
 * checklist or location applies.
 */
export function AssociationsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.association.create);
  const canEdit = useCan(ACTIONS.association.edit);
  const canArchive = useCan(ACTIONS.association.archive);
  const load = useCallback((q: AssociationQuery, signal: AbortSignal) => listAssociations(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_ASSOCIATION_QUERY, load);
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<AssociationOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [companies, setCompanies] = useState<Option[]>([]);
  const [fields, setFields] = useState<Option[]>([]);
  const canSeeChecklists = useCan(ACTIONS.checklist.view);
  const forms = useFormsClient();
  const [checklists, setChecklists] = useState<ChecklistOut[]>([]);

  useEffect(() => {
    if (!canSeeChecklists) return;
    const abort = new AbortController();
    listChecklists(forms, { size: 100 }, abort.signal).then(
      (page) => setChecklists(page.items),
      () => undefined, // the filter then offers no choices; the list still works
    );
    return () => abort.abort();
  }, [forms, canSeeChecklists]);

  function filterByChecklist(id: string): void {
    const chosen = checklists.find((c) => c.id === id);
    filter({
      checklistId: chosen?.id ?? "",
      checklistDepartmentIds: chosen?.departmentIds ?? [],
      checklistTagIds: chosen?.tagIds ?? [],
    });
  }

  useEffect(() => {
    const abort = new AbortController();
    listCompanies(client, { ...DEFAULT_COMPANY_QUERY, size: 100 }, abort.signal).then(
      (page) => setCompanies(page.items.map((c) => ({ value: c.id, label: c.name }))),
      () => undefined, // the filter then offers no choices; the list still works
    );
    listCustomFields(client, { ...DEFAULT_CUSTOM_FIELD_QUERY, size: 100 }, abort.signal).then(
      (page) => setFields(page.items.map((f) => ({ value: f.id, label: f.label }))),
      () => undefined, // the filter then offers no choices; the list still works
    );
    return () => abort.abort();
  }, [client]);

  async function act(run: () => Promise<unknown>, message: string): Promise<void> {
    try {
      await run();
      toast.show({ message, tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
  }

  const activeFilters = [
    query.search,
    query.companyId,
    query.customFieldId,
    query.appliesTo,
    query.checklistId,
    query.archived,
  ].filter(Boolean).length;
  return (
    <>
      <PageHeader
        title="Associations"
        description="Which custom fields are asked, on which checklists and where."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
              Add association
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load associations" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Associations"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(a) => a.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No associations found" description="Change the filters or add an association." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "association" : "associations"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox key={`search-${filterKey}`} label="Search associations" onSearch={(search) => filter({ search })} />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
              <FilterSelect
                label="Company"
                placeholder="Any company"
                value={query.companyId}
                options={companies}
                onChange={(e) => filter({ companyId: e.target.value })}
              />
              {canSeeChecklists ? (
                <FilterSelect
                  label="Checklist"
                  placeholder="Any checklist"
                  value={query.checklistId}
                  options={checklists.map((c) => ({ value: c.id, label: c.name }))}
                  onChange={(e) => filterByChecklist(e.target.value)}
                />
              ) : null}
              <FilterSelect
                label="Custom field"
                placeholder="Any custom field"
                value={query.customFieldId}
                options={fields}
                onChange={(e) => filter({ customFieldId: e.target.value })}
              />
              <FilterSelect
                label="Applies to"
                placeholder="Any"
                value={query.appliesTo}
                options={APPLIES_TO}
                onChange={(e) => filter({ appliesTo: e.target.value as "" | AppliesTo })}
              />
            </FilterBar>
          }
          rowActions={(a) => (
            <>
              {canEdit && a.status === 1 ? (
                <Button size="sm" aria-label={`Edit ${a.name}`} onClick={() => setEditing({ association: a })}>
                  Edit
                </Button>
              ) : null}
              {canArchive && a.status === 1 ? (
                <Button size="sm" variant="danger" aria-label={`Archive ${a.name}`} onClick={() => setArchiving(a)}>
                  Archive
                </Button>
              ) : null}
              {canArchive && a.status === 2 ? (
                <Button
                  size="sm"
                  aria-label={`Restore ${a.name}`}
                  onClick={() => void act(() => setAssociationArchived(client, a.id, false), "Association restored")}
                >
                  Restore
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {editing ? (
        <AssociationFormDialog
          association={editing.association}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            const saved = editing.association
              ? await updateAssociation(client, editing.association.id, body)
              : await createAssociation(client, body);
            toast.show({
              message: editing.association ? `${saved.name} updated` : `${saved.name} created`,
              tone: "success",
            });
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive association?"
        message={archiving ? `${archiving.name} stops applying. You can restore it later.` : ""}
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => setAssociationArchived(client, archiving.id, true), "Association archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}
