import { useCan, useHost } from "@getaudits/host-contract";
import {
  Button,
  ConfirmDialog,
  DataTable,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterSelect,
  PageHeader,
  SearchBox,
  Status,
  Switch,
  useToast,
  type Column,
  type SelectOption,
  type SortState,
  type StatusTone,
} from "@getaudits/ui-kit";
import { ColumnChooser } from "@getaudits/ui-parts/columns";
import { lazy, Suspense, useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { ChoiceBar, Pick, useChoice } from "../bulk/choosing";
import { ACTIONS } from "../features";
import { usePagedList } from "../shared/usePagedList";
import { ActivityDialog, VIEWER_ZONE } from "./ActivityDialog";
import { UserFormDialog } from "./UserFormDialog";
import {
  activeRoles,
  archiveUser,
  DEFAULT_USER_QUERY,
  inviteUser,
  licenceSeats,
  listUsers,
  PAGE_SIZES,
  resendInvite,
  resetSecondStep,
  restoreUser,
  STATUS_LABEL,
  TIER_LABEL,
  TIERS,
  updateUser,
  type LicenceSeatsOut,
  type UserOut,
  type UserQuery,
} from "./usersApi";

// The change window loads when someone first uses it.
const ChangeManyDialog = lazy(() => import("../bulk/ChangeManyDialog").then((m) => ({ default: m.ChangeManyDialog })));

type Editing = { mode: "invite" } | { mode: "edit"; user: UserOut } | null;

const time = (value: string | null | undefined) =>
  value ? <DateTimeText value={value} timeZone={VIEWER_ZONE} /> : "";

const STATUS_TONE: Record<string, StatusTone> = { active: "ok", invited: "run", expired: "wait" };
const STATUSES = [{ value: "", label: "All but archived" }, ...Object.entries(STATUS_LABEL).map(([value, label]) => ({ value, label }))];

const COLUMNS: (Column<UserOut> & { locked?: boolean })[] = [
  {
    key: "user",
    header: "User",
    sortable: true,
    locked: true,
    render: (u) => (
      <>
        {u.name}
        {u.isOwner ? " (Owner)" : null}
        <span className="ga-sub">{u.email}</span>
      </>
    ),
  },
  { key: "status", header: "Status", render: (u) => <Status tone={STATUS_TONE[u.displayStatus]}>{STATUS_LABEL[u.displayStatus]}</Status> },
  { key: "licence", header: "Licence", render: (u) => TIER_LABEL[u.licenceType] ?? u.licenceType },
  { key: "role", header: "Role", render: (u) => u.roleName ?? "No role" },
  { key: "tags", header: "Tags", render: (u) => u.tags.join(", ") },
  { key: "reportsTo", header: "Reports to", render: (u) => u.reportsToName ?? "" },
  { key: "lastActive", header: "Last active", render: (u) => time(u.lastActiveAt) },
  { key: "expiry", header: "Expiry", render: (u) => time(u.licenceExpiresAt) },
];

function SeatSummary({ seats }: { seats: LicenceSeatsOut }) {
  const n = seats.noAccessCount;
  return (
    <section aria-label="Licence seats" className="ga-seats__box">
      <ul className="ga-seats">
        {seats.tiers.map((t) => {
          const limited = t.seats !== null && t.seats !== undefined;
          return (
            <li key={t.licenceType}>
              <strong>{t.used}</strong> {limited ? `of ${t.seats}` : ""} {TIER_LABEL[t.licenceType]} licences{limited ? "" : ", no limit"}
              {limited ? <meter min={0} max={Math.max(t.seats!, 1)} value={t.used} aria-label={`${TIER_LABEL[t.licenceType]} licences used`} /> : null}
            </li>
          );
        })}
      </ul>
      {n > 0 ? (
        <p className="ga-hint">
          {n} active {n === 1 ? "user has" : "users have"} no access defined.
        </p>
      ) : null}
    </section>
  );
}

/**
 * Users list with seats, filters, column chooser and row actions (FR-002-05 to 15). Buttons
 * show only with their action; the platform service checks the action again.
 */
export function UsersPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const canInvite = useCan(ACTIONS.user.create);
  const canEdit = useCan(ACTIONS.user.edit);
  const canArchive = useCan(ACTIONS.user.archive);
  const { session } = useHost();
  // Only an Owner resets an Owner, and nobody their own (FR-031-13).
  const canReset = (u: UserOut) =>
    Boolean(u.secondStepOn) && u.id !== session.userId && (session.owner === true || (canEdit && !u.isOwner));

  const load = useCallback((q: UserQuery, signal: AbortSignal) => listUsers(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(DEFAULT_USER_QUERY, load);
  const [seats, setSeats] = useState<LicenceSeatsOut | null>(null);
  const [seatsKey, setSeatsKey] = useState(0);
  const [roles, setRoles] = useState<SelectOption[]>([]);
  const [visible, setVisible] = useState(COLUMNS.map((c) => c.key));
  const [filterKey, setFilterKey] = useState(0);
  const [editing, setEditing] = useState<Editing>(null);
  const [archiving, setArchiving] = useState<UserOut | null>(null);
  const [resetting, setResetting] = useState<UserOut | null>(null);
  const [busy, setBusy] = useState(false);
  const [activityOf, setActivityOf] = useState<UserOut | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    licenceSeats(client, controller.signal).then(setSeats, (err: unknown) => {
      if (!isAbort(err)) setSeats(null);
    });
    return () => controller.abort();
  }, [client, seatsKey]);

  // Someone who may not see roles gets the list without this filter.
  useEffect(() => {
    const controller = new AbortController();
    activeRoles(client, controller.signal).then(
      (found) => setRoles(found.map((r) => ({ value: r.id, label: r.name }))),
      () => undefined,
    );
    return () => controller.abort();
  }, [client]);

  function refresh(): void {
    reload();
    setSeatsKey((k) => k + 1);
  }

  async function act(run: () => Promise<unknown>, message: string): Promise<void> {
    try {
      await run();
      toast.show({ message, tone: "success" });
      refresh();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
  }

  async function confirmArchive(): Promise<void> {
    if (!archiving) return;
    setBusy(true);
    await act(() => archiveUser(client, archiving.id), "User archived");
    setBusy(false);
    setArchiving(null);
  }

  async function confirmReset(): Promise<void> {
    if (!resetting) return;
    setBusy(true);
    await act(() => resetSecondStep(client, resetting.id), "Second step reset");
    setBusy(false);
    setResetting(null);
  }

  const sort: SortState = { key: "user", direction: query.sort.startsWith("-") ? "desc" : "asc" };
  const activeFilters = [query.search, query.licence, query.role, query.status, query.access].filter(Boolean).length;
  // Many at once is for people who are not archived (032).
  const page = canEdit && query.status !== "archived" ? (data?.items ?? []).map((u) => u.id) : [];
  const { search, licence, role, status, access } = query;
  const choice = useChoice(JSON.stringify({ search, licence, role, status, access }), page);
  const [changing, setChanging] = useState(false);
  const pickable = page.length > 0;
  const columns = COLUMNS.filter((c) => visible.includes(c.key)).map((c) =>
    pickable && c.key === "user"
      ? {
          ...c,
          render: (u: UserOut) => (
            <Pick choice={choice} id={u.id} name={u.name}>
              {c.render!(u)}
            </Pick>
          ),
        }
      : c,
  );

  return (
    <>
      <PageHeader
        title="Users"
        description="Who can sign in, what they can do and where."
        actions={
          <>
            {canEdit ? <Link to="/configuration/past-changes">Past changes</Link> : null}
            {canInvite ? (
              <Button variant="primary" className="ga-button--add" onClick={() => setEditing({ mode: "invite" })}>
                Invite someone
              </Button>
            ) : null}
          </>
        }
      />
      {seats ? <SeatSummary seats={seats} /> : null}
      {error ? (
        <ErrorPanel title="Could not load users" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Users"
          columns={columns}
          rows={data?.items ?? []}
          getRowId={(u) => u.id}
          page={query.page}
          size={query.size}
          sizeOptions={PAGE_SIZES}
          total={data?.total ?? 0}
          loading={loading}
          sort={sort}
          onChange={({ page, size, sort: next }) => {
            const wanted = next?.direction === "desc" ? "-name" : "name";
            if (wanted !== query.sort) filter({ sort: wanted });
            else setPage(page, size);
          }}
          emptyState={<EmptyState title="No users found" description="Change the filters or invite someone." />}
          filters={
            <>
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "user" : "users"}`}
              activeCount={activeFilters}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox
                    key={`search-${filterKey}`}
                    label="Search users"
                    placeholder="Search by name or email"
                    onSearch={(search) => filter({ search })}
                  />
              }
            >
              <Switch
                label="Status"
                options={STATUSES}
                value={query.status}
                onChange={(status) => filter({ status: status as UserQuery["status"] })}
              />
              <FilterSelect
                label="Licence"
                placeholder="All licences"
                options={TIERS.map((t) => ({ value: t, label: TIER_LABEL[t]! }))}
                value={query.licence}
                onChange={(e) => filter({ licence: e.target.value as UserQuery["licence"] })}
              />
              {roles.length > 0 ? (
                <FilterSelect
                  label="Role"
                  placeholder="All roles"
                  options={roles}
                  value={query.role}
                  onChange={(e) => filter({ role: e.target.value })}
                />
              ) : null}
              <FilterSelect
                label="Access"
                placeholder="Any access"
                options={[
                  { value: "none", label: "No access defined" },
                  { value: "defined", label: "Access defined" },
                ]}
                value={query.access}
                onChange={(e) => filter({ access: e.target.value as UserQuery["access"] })}
              />
              <ColumnChooser
                columns={COLUMNS.map((c) => ({ key: c.key, label: c.header, locked: c.locked }))}
                visible={visible}
                onChange={setVisible}
              />
            </FilterBar>
            {pickable ? (
              <ChoiceBar choice={choice} kind="user" page={page} total={data?.total ?? 0} onChange={() => setChanging(true)} />
            ) : null}
            </>
          }
          rowActions={(u) => (
            <>
              {canEdit ? (
                <Button size="sm" aria-label={`Edit ${u.name}`} onClick={() => setEditing({ mode: "edit", user: u })}>
                  Edit
                </Button>
              ) : null}
              {canInvite && u.displayStatus === "invited" ? (
                <Button
                  size="sm"
                  aria-label={`Resend invite to ${u.name}`}
                  onClick={() => void act(() => resendInvite(client, u.id), "Invitation sent again")}
                >
                  Resend invite
                </Button>
              ) : null}
              {canReset(u) ? (
                <Button size="sm" aria-label={`Reset second step of ${u.name}`} onClick={() => setResetting(u)}>
                  Reset second step
                </Button>
              ) : null}
              {canArchive && !u.isOwner && u.status !== 2 ? (
                <Button size="sm" variant="danger" aria-label={`Archive ${u.name}`} onClick={() => setArchiving(u)}>
                  Archive
                </Button>
              ) : null}
              {canArchive && u.status === 2 ? (
                <Button
                  size="sm"
                  aria-label={`Restore ${u.name}`}
                  onClick={() => void act(() => restoreUser(client, u.id), "User restored")}
                >
                  Restore
                </Button>
              ) : null}
              <Button size="sm" aria-label={`Activity of ${u.name}`} onClick={() => setActivityOf(u)}>
                Activity
              </Button>
            </>
          )}
        />
      )}
      {changing ? (
        <Suspense fallback={null}>
          <ChangeManyDialog
            kind="user"
            count={choice.all ? (data?.total ?? 0) : choice.ids.size}
            target={
              choice.all
                ? {
                    match: {
                      search: search || undefined,
                      licence: licence || undefined,
                      roleId: role || undefined,
                      status: status && status !== "archived" ? status : undefined,
                      access: access || undefined,
                    },
                  }
                : { ids: [...choice.ids] }
            }
            onClose={() => setChanging(false)}
            onSaved={refresh}
          />
        </Suspense>
      ) : null}
      {editing ? (
        <UserFormDialog
          user={editing.mode === "edit" ? editing.user : undefined}
          onClose={() => setEditing(null)}
          onInvite={async (body) => {
            await inviteUser(client, body);
            toast.show({ message: "Invitation sent", tone: "success" });
            setEditing(null);
            refresh();
          }}
          onUpdate={async (id, body) => {
            await updateUser(client, id, body);
            toast.show({ message: "User updated", tone: "success" });
            setEditing(null);
            refresh();
          }}
        />
      ) : null}
      {activityOf ? <ActivityDialog user={activityOf} onClose={() => setActivityOf(null)} /> : null}
      <ConfirmDialog
        open={resetting !== null}
        title="Reset the second step?"
        message={
          resetting
            ? `First make sure it is really ${resetting.name} asking. It turns off the code at sign-in, signs them out on every device and emails them. They can set it up again on their new phone.`
            : ""
        }
        confirmLabel="Reset and sign them out"
        tone="danger"
        busy={busy}
        onCancel={() => setResetting(null)}
        onConfirm={() => void confirmReset()}
      />
      <ConfirmDialog
        open={archiving !== null}
        title="Archive user?"
        message={
          archiving
            ? `${archiving.name} will no longer be able to sign in and frees a seat. Their records keep their name, and they can be restored.`
            : ""
        }
        confirmLabel="Archive"
        tone="danger"
        busy={busy}
        onCancel={() => setArchiving(null)}
        onConfirm={() => void confirmArchive()}
      />
    </>
  );
}
