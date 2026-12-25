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
import {
  createPerson,
  DEFAULT_LIST_QUERY,
  listPeople,
  locationsText,
  setPersonArchived,
  updatePerson,
  useAuditsClient,
  type ListQuery,
  type PersonSeenOut,
} from "./peopleApi";
import { PersonSeenFormDialog } from "./PersonSeenFormDialog";

const COLUMNS: Column<PersonSeenOut>[] = [
  {
    key: "name",
    header: "Person",
    render: (p) => (
      <>
        {p.name}
        {p.reference ? <span className="ga-sub">{p.reference}</span> : null}
      </>
    ),
  },
  { key: "role", header: "Role", render: (p) => p.role },
  { key: "locations", header: "Locations", render: (p) => locationsText(p.locationIds) },
  { key: "status", header: "Status", render: (p) => <RecordStatus archived={p.archived} /> },
];

type Editing = { person?: PersonSeenOut } | null;

/**
 * People seen: the people an audit can be about, such as staff or residents (FR-009-25). A
 * checklist that asks for the person seen offers the active ones at the audit's location.
 */
export function PeopleSeenPage() {
  const client = useAuditsClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.personSeen.create);
  const canEdit = useCan(ACTIONS.personSeen.edit);
  const canArchive = useCan(ACTIONS.personSeen.archive);
  const load = useCallback((q: ListQuery, signal: AbortSignal) => listPeople(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_LIST_QUERY, load);
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<PersonSeenOut | null>(null);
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
        title="People seen"
        description="People an auditor can say they met on site. They do not sign in."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
              Add person
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load people seen" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="People seen"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(p) => p.id}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No people found" description="Change the filters or add a person." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "person" : "people"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox key={`search-${filterKey}`} label="Search people" onSearch={(search) => filter({ search })} />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
            </FilterBar>
          }
          rowActions={(p) => (
            <>
              {canEdit && !p.archived ? (
                <Button size="sm" aria-label={`Edit ${p.name}`} onClick={() => setEditing({ person: p })}>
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
                  onClick={() => void act(() => setPersonArchived(client, p.id, false), "Person restored")}
                >
                  Restore
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {editing ? (
        <PersonSeenFormDialog
          person={editing.person}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            if (editing.person) await updatePerson(client, editing.person.id, body);
            else await createPerson(client, body);
            toast.show({ message: editing.person ? "Person updated" : "Person added", tone: "success" });
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive person?"
        message={
          archiving
            ? `${archiving.name} stays on past audits and reports but is no longer offered when an audit starts. You can restore them later.`
            : ""
        }
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => setPersonArchived(client, archiving.id, true), "Person archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}
