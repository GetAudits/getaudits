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
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { ACTIONS } from "../features";
import { usePagedList } from "../shared/usePagedList";
import { PAGE_SIZES, TIER_LABEL } from "../users/usersApi";
import { RoleFormDialog } from "./RoleFormDialog";
import {
  archiveRole,
  createRole,
  DEFAULT_ACCESS_QUERY,
  listRoles,
  restoreRole,
  updateRole,
  type AccessQuery,
  type RoleOut,
} from "./accessApi";

const COLUMNS: Column<RoleOut>[] = [
  {
    key: "name",
    header: "Role",
    render: (r) => (
      <>
        {r.name}
        {r.isSystem ? <span className="ga-sub">Built in</span> : null}
      </>
    ),
  },
  { key: "licence", header: "Licence", render: (r) => TIER_LABEL[r.licenceType] ?? r.licenceType },
  { key: "sets", header: "Permission sets", render: (r) => r.policies.map((p) => p.name).join(", ") },
  { key: "users", header: "Users", render: (r) => String(r.userCount) },
];

type Editing = { role?: RoleOut } | null;

/** Roles list with create, edit, archive and restore (FR-002-16 to 19). System roles are read only. */
export function RolesPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.role.create);
  const canEdit = useCan(ACTIONS.role.edit);
  const canArchive = useCan(ACTIONS.role.archive);
  const load = useCallback((q: AccessQuery, signal: AbortSignal) => listRoles(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(DEFAULT_ACCESS_QUERY, load);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<RoleOut | null>(null);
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

  return (
    <>
      <PageHeader
        title="Roles"
        description="A role bundles permission sets. Give each person one role."
        actions={
          canCreate ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
              Add role
            </Button>
          ) : undefined
        }
      />
      {error ? (
        <ErrorPanel title="Could not load roles" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Roles"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(r) => r.id}
          page={query.page}
          size={query.size}
          sizeOptions={PAGE_SIZES}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No roles found" />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "role" : "roles"}`} activeCount={query.archived ? 1 : 0} onClear={() => filter({ archived: false })}>
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
            </FilterBar>
          }
          rowActions={(r) =>
            r.isSystem ? null : (
              <>
                {canEdit && r.status === 1 ? (
                  <Button size="sm" aria-label={`Edit ${r.name}`} onClick={() => setEditing({ role: r })}>
                    Edit
                  </Button>
                ) : null}
                {canArchive && r.status === 1 ? (
                  <Button size="sm" variant="danger" aria-label={`Archive ${r.name}`} onClick={() => setArchiving(r)}>
                    Archive
                  </Button>
                ) : null}
                {canArchive && r.status === 2 ? (
                  <Button
                    size="sm"
                    aria-label={`Restore ${r.name}`}
                    onClick={() => void act(() => restoreRole(client, r.id), "Role restored")}
                  >
                    Restore
                  </Button>
                ) : null}
              </>
            )
          }
        />
      )}
      {editing ? (
        <RoleFormDialog
          role={editing.role}
          onClose={() => setEditing(null)}
          onSave={async (body, confirm) => {
            if (editing.role) await updateRole(client, editing.role.id, body, confirm);
            else await createRole(client, body);
            toast.show({ message: editing.role ? "Role updated" : "Role created", tone: "success" });
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive role?"
        message={archiving ? `${archiving.name} can be restored later. A role still held by people cannot be archived.` : ""}
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => archiveRole(client, archiving.id), "Role archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}
