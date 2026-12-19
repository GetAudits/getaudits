import { useCan } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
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
import { PolicyBuilder } from "./PolicyBuilder";
import { PreviewAccessDialog } from "./PreviewAccessDialog";
import {
  archivePolicy,
  createPolicy,
  DEFAULT_ACCESS_QUERY,
  listPolicies,
  restorePolicy,
  updatePolicy,
  type AccessQuery,
  type PolicyOut,
} from "./accessApi";

const COLUMNS: Column<PolicyOut>[] = [
  {
    key: "name",
    header: "Permission set",
    render: (p) => (
      <>
        {p.name}
        {p.isSystem ? <span className="ga-tag"> System</span> : null}
      </>
    ),
  },
  { key: "licence", header: "Licence", render: (p) => TIER_LABEL[p.licenceType] ?? p.licenceType },
  { key: "roles", header: "Roles", render: (p) => String(p.roleCount) },
  { key: "users", header: "Users", render: (p) => String(p.userCount) },
];

/** Permission sets with the builder and the access preview (FR-002-20 to 28). */
export function PermissionsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.policy.create);
  const canEdit = useCan(ACTIONS.policy.edit);
  const canArchive = useCan(ACTIONS.policy.archive);
  const load = useCallback((q: AccessQuery, signal: AbortSignal) => listPolicies(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(DEFAULT_ACCESS_QUERY, load);
  const [editing, setEditing] = useState<{ policy?: PolicyOut } | null>(null);
  const [previewing, setPreviewing] = useState<string[] | null>(null);
  const [archiving, setArchiving] = useState<PolicyOut | null>(null);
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

  const items = data?.items ?? [];
  return (
    <>
      <PageHeader
        title="Permission sets"
        actions={
          <>
            {items.length ? <Button onClick={() => setPreviewing([])}>Preview access</Button> : null}
            {canCreate ? (
              <Button variant="primary" onClick={() => setEditing({})}>
                New permission set
              </Button>
            ) : null}
          </>
        }
      />
      {error ? (
        <ErrorPanel title="Could not load permission sets" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Permission sets"
          columns={COLUMNS}
          rows={items}
          getRowId={(p) => p.id}
          page={query.page}
          size={query.size}
          sizeOptions={PAGE_SIZES}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No permission sets found" />}
          filters={
            <FilterBar activeCount={query.archived ? 1 : 0} onClear={() => filter({ archived: false })}>
              <Checkbox
                label="Show archived"
                checked={query.archived}
                onChange={(e) => filter({ archived: e.target.checked })}
              />
            </FilterBar>
          }
          rowActions={(p) => (
            <>
              <Button size="sm" aria-label={`Preview ${p.name}`} onClick={() => setPreviewing([p.id])}>
                Preview
              </Button>
              {canEdit && !p.isSystem && p.status === 1 ? (
                <Button size="sm" aria-label={`Edit ${p.name}`} onClick={() => setEditing({ policy: p })}>
                  Edit
                </Button>
              ) : null}
              {canArchive && !p.isSystem && p.status === 1 ? (
                <Button size="sm" variant="danger" aria-label={`Archive ${p.name}`} onClick={() => setArchiving(p)}>
                  Archive
                </Button>
              ) : null}
              {canArchive && p.status === 2 ? (
                <Button
                  size="sm"
                  aria-label={`Restore ${p.name}`}
                  onClick={() => void act(() => restorePolicy(client, p.id), "Permission set restored")}
                >
                  Restore
                </Button>
              ) : null}
            </>
          )}
        />
      )}
      {editing ? (
        <PolicyBuilder
          policy={editing.policy}
          onClose={() => setEditing(null)}
          onSave={async (body) => {
            if (editing.policy) await updatePolicy(client, editing.policy.id, body);
            else await createPolicy(client, body);
            toast.show({ message: editing.policy ? "Permission set updated" : "Permission set created", tone: "success" });
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      {previewing ? (
        <PreviewAccessDialog policies={items} initial={previewing} onClose={() => setPreviewing(null)} />
      ) : null}
      <ConfirmDialog
        open={archiving !== null}
        title="Archive permission set?"
        message={archiving ? `${archiving.name} can be restored later. A set used by a role cannot be archived.` : ""}
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return;
          setBusy(true);
          void act(() => archivePolicy(client, archiving.id), "Permission set archived").finally(() => {
            setBusy(false);
            setArchiving(null);
          });
        }}
      />
    </>
  );
}
