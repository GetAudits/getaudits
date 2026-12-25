import { useCan } from "@getaudits/host-contract";
import {
  ArchiveSwitch,
  Button,
  ConfirmDialog,
  DataTable,
  DateTimeText,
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
import { ACTIONS } from "../features";
import { usePagedList } from "../shared/usePagedList";
import { VIEWER_ZONE } from "../users/ActivityDialog";
import { PAGE_SIZES, TIER_LABEL, TIERS } from "../users/usersApi";
import { PolicyBuilder } from "./PolicyBuilder";
import { PreviewAccessDialog } from "./PreviewAccessDialog";
import {
  accessSummary,
  archivePolicy,
  catalogue,
  createPolicy,
  DEFAULT_POLICY_QUERY,
  listPolicies,
  restorePolicy,
  scopeSummary,
  updatePolicy,
  type PolicyOut,
  type PolicyQuery,
} from "./accessApi";

const COLUMNS: Column<PolicyOut>[] = [
  {
    key: "name",
    header: "Permission set",
    render: (p) => (
      <>
        {p.name}
        {p.isSystem ? <span className="ga-sub">Built in</span> : null}
      </>
    ),
  },
  { key: "licence", header: "Licence", render: (p) => TIER_LABEL[p.licenceType] ?? p.licenceType },
  { key: "access", header: "Access", render: (p) => accessSummary(p.levels) },
  { key: "scope", header: "Scope", render: (p) => scopeSummary(p) },
  { key: "roles", header: "Roles", render: (p) => String(p.roleCount) },
  { key: "users", header: "Users", render: (p) => String(p.userCount) },
  { key: "updated", header: "Updated", render: (p) => <DateTimeText value={p.updatedAt} timeZone={VIEWER_ZONE} /> },
  { key: "status", header: "Status", render: (p) => <RecordStatus archived={p.status !== 1} /> },
];

const SCOPES = [
  { value: "all", label: "All data" },
  { value: "limited", label: "A selection" },
];
const DATA_SCOPES = [
  { value: "companies", label: "By company" },
  { value: "locations", label: "Specific locations" },
  { value: "tags", label: "By tag" },
  { value: "hierarchy", label: "By hierarchy node" },
  { value: "departments", label: "By department" },
];
const ROLE_USE = [
  { value: "used", label: "In a role" },
  { value: "unused", label: "In no role" },
];
const USER_USE = [
  { value: "with", label: "Has users" },
  { value: "without", label: "No users" },
];

/** Permission sets with the builder and the access preview (FR-002-20 to 28). */
export function PermissionsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(ACTIONS.policy.create);
  const canEdit = useCan(ACTIONS.policy.edit);
  const canArchive = useCan(ACTIONS.policy.archive);
  const load = useCallback((q: PolicyQuery, signal: AbortSignal) => listPolicies(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_POLICY_QUERY, load);
  const [features, setFeatures] = useState<{ value: string; label: string }[]>([]);
  const [filterKey, setFilterKey] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    catalogue(client, abort.signal).then(
      (c) => setFeatures(c.rows.filter((r) => !r.comingSoon).map((r) => ({ value: r.feature, label: r.label }))),
      () => setFeatures([]),
    );
    return () => abort.abort();
  }, [client]);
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
        description="What someone can do, and the data they can do it to."
        actions={
          <>
            {items.length ? <Button onClick={() => setPreviewing([])}>Preview access</Button> : null}
            {canCreate ? (
              <Button variant="primary" className="ga-button--add" onClick={() => setEditing({})}>
                Add permission set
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
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "permission set" : "permission sets"}`}
              activeCount={
                [query.search, query.licence, query.feature, query.scope, query.dataScope, query.roles, query.users, query.archived].filter(
                  Boolean,
                ).length
              }
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox key={`search-${filterKey}`} label="Search permission sets" onSearch={(search) => filter({ search })} />
              }
            >
              <ArchiveSwitch archived={query.archived} onChange={(archived) => filter({ archived })} />
              <FilterSelect
                label="Licence"
                placeholder="Any licence"
                value={query.licence}
                options={TIERS.map((t) => ({ value: t, label: TIER_LABEL[t]! }))}
                onChange={(e) => filter({ licence: e.target.value as PolicyQuery["licence"] })}
              />
              <FilterSelect
                label="Access to"
                placeholder="Any feature"
                value={query.feature}
                options={features}
                onChange={(e) => filter({ feature: e.target.value })}
              />
              <FilterSelect
                label="Scope"
                placeholder="Any scope"
                value={query.scope}
                options={SCOPES}
                onChange={(e) => filter({ scope: e.target.value as PolicyQuery["scope"] })}
              />
              <FilterSelect
                label="Data scope"
                placeholder="Any selection"
                value={query.dataScope}
                options={DATA_SCOPES}
                onChange={(e) => filter({ dataScope: e.target.value as PolicyQuery["dataScope"] })}
              />
              <FilterSelect
                label="Roles"
                placeholder="Any"
                value={query.roles}
                options={ROLE_USE}
                onChange={(e) => filter({ roles: e.target.value as PolicyQuery["roles"] })}
              />
              <FilterSelect
                label="Users"
                placeholder="Any"
                value={query.users}
                options={USER_USE}
                onChange={(e) => filter({ users: e.target.value as PolicyQuery["users"] })}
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
