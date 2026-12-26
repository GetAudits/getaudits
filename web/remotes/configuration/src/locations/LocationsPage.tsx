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
import { lazy, Suspense, useCallback, useState } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { ChoiceBar, Pick, useChoice } from "../bulk/choosing";
import { ACTIONS } from "../features";
import { usePagedList } from "../shared/usePagedList";
import { LocationFormDialog } from "./LocationFormDialog";
import {
  archiveLocation,
  createLocation,
  DEFAULT_LOCATION_QUERY,
  listLocations,
  LOCATION_STATUS,
  updateLocation,
  type LocationIn,
  type LocationOut,
  type LocationQuery,
} from "./locationsApi";

// The change window loads when someone first uses it.
const ChangeManyDialog = lazy(() => import("../bulk/ChangeManyDialog").then((m) => ({ default: m.ChangeManyDialog })));

type Editing = { mode: "create" } | { mode: "edit"; location: LocationOut } | null;

const COLUMNS: Column<LocationOut>[] = [
  {
    key: "name",
    header: "Location",
    render: (l) => (
      <>
        {l.name}
        <span className="ga-sub">{[l.city, l.timeZone].filter(Boolean).join(", ")}</span>
      </>
    ),
  },
  { key: "code", header: "Code" },
  {
    key: "tags",
    header: "Tags",
    render: (l) =>
      l.tags.length > 0 ? (
        <span className="ga-tags__list">
          {l.tags.map((t) => (
            <span key={t} className="ga-tag">
              {t}
            </span>
          ))}
        </span>
      ) : (
        ""
      ),
  },
  {
    key: "status",
    header: "Status",
    render: (l) => <RecordStatus archived={l.status === LOCATION_STATUS.archived} />,
  },
];

/**
 * Locations of the selected company with server paging and filters, plus create, edit and
 * archive (FR-001-10). The server returns only locations in the user's scope (AC-001-08).
 */
export function LocationsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.location.create);
  const canEdit = useCan(ACTIONS.location.edit);
  const canArchive = useCan(ACTIONS.location.archive);

  const load = useCallback((q: LocationQuery, signal: AbortSignal) => listLocations(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_LOCATION_QUERY, load);
  // Bumped by "Clear filters" so the uncontrolled search boxes start empty again.
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<LocationOut | null>(null);
  const [archiveBusy, setArchiveBusy] = useState(false);

  async function save(body: LocationIn): Promise<void> {
    if (editing?.mode === "edit") {
      await updateLocation(client, editing.location.id, body);
      toast.show({ message: "Location updated", tone: "success" });
    } else {
      await createLocation(client, body);
      toast.show({ message: "Location created", tone: "success" });
    }
    setEditing(null);
    reload();
  }

  async function confirmArchive(): Promise<void> {
    if (!archiving) return;
    setArchiveBusy(true);
    try {
      await archiveLocation(client, archiving.id);
      toast.show({ message: "Location archived", tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setArchiveBusy(false);
      setArchiving(null);
    }
  }

  // Many at once is for active locations only: an archived one cannot be edited (032).
  const page = canEdit && !query.archived ? (data?.items ?? []).map((l) => l.id) : [];
  const { search, code, tag } = query;
  const choice = useChoice(JSON.stringify({ search, code, tag }), page);
  const [changing, setChanging] = useState(false);
  const pickable = page.length > 0;
  const columns = pickable
    ? COLUMNS.map((c, i) =>
        i === 0
          ? {
              ...c,
              render: (l: LocationOut) => (
                <Pick choice={choice} id={l.id} name={l.name}>
                  {c.render!(l)}
                </Pick>
              ),
            }
          : c,
      )
    : COLUMNS;

  const activeFilters = [query.search, query.code, query.tag, query.archived].filter(Boolean).length;
  const showActions = canEdit || canArchive;

  return (
    <>
      <PageHeader
        title="Locations"
        description="Where audits happen. Each place keeps its own time zone, people and checklists."
        actions={
          <>
            {canEdit ? <Link to="/configuration/past-changes">Past changes</Link> : null}
            {canCreate ? (
              <Button variant="primary" className="ga-button--add" onClick={() => setEditing({ mode: "create" })}>
                Add location
              </Button>
            ) : null}
          </>
        }
      />
      {error ? (
        <ErrorPanel title="Could not load locations" message={error.message} code={error.code} onRetry={reload} />
      ) : (
        <DataTable
          caption="Locations"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(l) => l.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No locations found" description="Change the filters or add a location." />}
          filters={
            <>
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "location" : "locations"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              moreCount={[query.code, query.tag].filter(Boolean).length}
              more={
                <>
                  <SearchBox key={`code-${filterKey}`} label="Code" showLabel onSearch={(code) => filter({ code })} />
                  <SearchBox key={`tag-${filterKey}`} label="Tag" showLabel onSearch={(tag) => filter({ tag })} />
                </>
              }
              search={
                <SearchBox
                    key={`search-${filterKey}`}
                    label="Search locations"
                    placeholder="Search by name or code"
                    onSearch={(search) => filter({ search })}
                  />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
            </FilterBar>
            {pickable ? (
              <ChoiceBar choice={choice} kind="location" page={page} total={data?.total ?? 0} onChange={() => setChanging(true)} />
            ) : null}
            </>
          }
          rowActions={
            showActions
              ? (l) => (
                  <>
                    {canEdit ? (
                      <Button size="sm" aria-label={`Edit ${l.name}`} onClick={() => setEditing({ mode: "edit", location: l })}>
                        Edit
                      </Button>
                    ) : null}
                    {canArchive && l.status !== LOCATION_STATUS.archived ? (
                      <Button size="sm" variant="danger" aria-label={`Archive ${l.name}`} onClick={() => setArchiving(l)}>
                        Archive
                      </Button>
                    ) : null}
                  </>
                )
              : undefined
          }
        />
      )}
      {changing ? (
        <Suspense fallback={null}>
          <ChangeManyDialog
            kind="location"
            count={choice.all ? (data?.total ?? 0) : choice.ids.size}
            target={
              choice.all
                ? { match: { search: search || undefined, code: code || undefined, tags: tag ? [tag] : undefined } }
                : { ids: [...choice.ids] }
            }
            onClose={() => setChanging(false)}
            onSaved={reload}
          />
        </Suspense>
      ) : null}
      {editing ? (
        <LocationFormDialog
          client={client}
          location={editing.mode === "edit" ? editing.location : undefined}
          onClose={() => setEditing(null)}
          onSubmit={save}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive location?"
        message={
          archiving
            ? `${archiving.name} will be hidden from lists and new schedules. Its history is kept and it can be found with "Show archived".`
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
