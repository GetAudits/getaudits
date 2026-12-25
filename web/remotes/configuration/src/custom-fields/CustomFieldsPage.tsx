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
import { useCallback, useEffect, useMemo, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { DEFAULT_ASSOCIATION_QUERY, listAssociations } from "../associations/associationsApi";
import { ACTIONS } from "../features";
import { usePagedList } from "../shared/usePagedList";
import { CustomFieldFormDialog } from "./CustomFieldFormDialog";
import {
  createCustomField,
  DEFAULT_CUSTOM_FIELD_QUERY,
  FIELD_TYPES,
  listCustomFields,
  setCustomFieldArchived,
  TYPE_LABEL,
  updateCustomField,
  type CustomFieldOut,
  type CustomFieldQuery,
  type FieldType,
} from "./customFieldsApi";

const yesNo = (v: boolean) => (v ? "Yes" : "No");
const COLUMNS: Column<CustomFieldOut>[] = [
  {
    key: "fieldName",
    header: "Field",
    render: (f) => (
      <>
        {f.label}
        <span className="ga-sub">{f.fieldName}</span>
      </>
    ),
  },
  { key: "type", header: "Type", render: (f) => TYPE_LABEL[f.fieldType] ?? f.fieldType },
  { key: "mandatory", header: "Mandatory", render: (f) => yesNo(f.mandatory) },
  { key: "inApp", header: "In app", render: (f) => yesNo(f.showInApp) },
  { key: "status", header: "Status", render: (f) => <RecordStatus archived={f.status !== 1} /> },
];
const ASSOCIATIONS_COLUMN: Column<CustomFieldOut> = {
  key: "associations",
  header: "Associations",
  render: (f) => (f.associations?.length ? f.associations.map((a) => a.name).join(", ") : "None"),
};
const ANY_YES_NO = [
  { value: "true", label: "Yes" },
  { value: "false", label: "No" },
];

type Editing = { field?: CustomFieldOut } | null;

/**
 * Custom fields with filters for type, mandatory, in app and archived; create, edit, archive and
 * restore (FR-002-37 to 39). The association column joins with group 3 (associations).
 */
export function CustomFieldsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.customField.create);
  const canEdit = useCan(ACTIONS.customField.edit);
  const canArchive = useCan(ACTIONS.customField.archive);
  const load = useCallback((q: CustomFieldQuery, signal: AbortSignal) => listCustomFields(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_CUSTOM_FIELD_QUERY, load);
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<CustomFieldOut | null>(null);
  const [busy, setBusy] = useState(false);
  const canSeeAssociations = useCan(ACTIONS.association.view);
  const [associations, setAssociations] = useState<{ value: string; label: string }[]>([]);
  const columns = useMemo(
    () => (canSeeAssociations ? [...COLUMNS.slice(0, -1), ASSOCIATIONS_COLUMN, COLUMNS.at(-1)!] : COLUMNS),
    [canSeeAssociations],
  );

  useEffect(() => {
    if (!canSeeAssociations) return;
    const abort = new AbortController();
    listAssociations(client, { ...DEFAULT_ASSOCIATION_QUERY, size: 100 }, abort.signal).then(
      (page) => setAssociations(page.items.map((a) => ({ value: a.id, label: a.name }))),
      () => undefined, // the filter then offers no choices; the list still works
    );
    return () => abort.abort();
  }, [client, canSeeAssociations]);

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
    query.fieldType,
    query.mandatory,
    query.showInApp,
    query.associationId,
    query.archived,
  ].filter(Boolean).length;
  return (
    <>
      <PageHeader
        title="Custom fields"
        description="Extra details asked when an audit starts."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
              Add custom field
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load custom fields" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Custom fields"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(f) => f.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No custom fields found" description="Change the filters or add a field." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "custom field" : "custom fields"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox key={`search-${filterKey}`} label="Search custom fields" onSearch={(search) => filter({ search })} />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
              <FilterSelect
                label="Type"
                placeholder="Any type"
                value={query.fieldType}
                options={FIELD_TYPES}
                onChange={(e) => filter({ fieldType: e.target.value as "" | FieldType })}
              />
              <FilterSelect
                label="Mandatory"
                placeholder="Any"
                value={query.mandatory}
                options={ANY_YES_NO}
                onChange={(e) => filter({ mandatory: e.target.value as CustomFieldQuery["mandatory"] })}
              />
              <FilterSelect
                label="In app"
                placeholder="Any"
                value={query.showInApp}
                options={ANY_YES_NO}
                onChange={(e) => filter({ showInApp: e.target.value as CustomFieldQuery["showInApp"] })}
              />
              {canSeeAssociations ? (
                <FilterSelect
                  label="Association"
                  placeholder="Any association"
                  value={query.associationId}
                  options={associations}
                  onChange={(e) => filter({ associationId: e.target.value })}
                />
              ) : null}
            </FilterBar>
          }
          rowName={(f) => f.fieldName}
          rowActions={(f) => (
            <>
              {canEdit && f.status === 1 ? (
                <Button size="sm" aria-label={`Edit ${f.fieldName}`} onClick={() => setEditing({ field: f })}>
                  Edit
                </Button>
              ) : null}
              {canArchive && f.status === 1 ? (
                <Button size="sm" variant="danger" aria-label={`Archive ${f.fieldName}`} onClick={() => setArchiving(f)}>
                  Archive
                </Button>
              ) : null}
              {canArchive && f.status === 2 ? (
                <Button
                  size="sm"
                  aria-label={`Restore ${f.fieldName}`}
                  onClick={() => void act(() => setCustomFieldArchived(client, f.id, false), "Custom field restored")}
                >
                  Restore
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {editing ? (
        <CustomFieldFormDialog
          field={editing.field}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            if (editing.field) await updateCustomField(client, editing.field.id, body);
            else await createCustomField(client, body);
            toast.show({ message: editing.field ? "Custom field updated" : "Custom field created", tone: "success" });
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive custom field?"
        message={archiving ? `${archiving.label} stops being asked for. Recorded answers are kept. You can restore it later.` : ""}
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => setCustomFieldArchived(client, archiving.id, true), "Custom field archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}
