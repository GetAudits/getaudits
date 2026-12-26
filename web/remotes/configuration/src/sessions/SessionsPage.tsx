import {
  Button,
  ConfirmDialog,
  DataTable,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  FilterBar,
  PageHeader,
  SearchBox,
  Status,
  Switch,
  useToast,
  type Column,
} from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { Link } from "react-router";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import {
  endSessionApiPlatformSessionsSessionIdEndPost,
  endUserSessionsApiPlatformUsersUserIdSessionsEndPost,
  listSessionsApiPlatformSessionsGet,
} from "../api/generated/sdk.gen";
import type { SessionOut } from "../api/generated/types.gen";
import { usePagedList } from "../shared/usePagedList";
import { VIEWER_ZONE } from "../users/ActivityDialog";

type Shown = "active" | "ended" | "all";
type Query = { search: string; status: Shown; page: number; size: number };
const START: Query = { search: "", status: "active", page: 1, size: 20 };

/** A country's name in English, or its two letters when the browser does not know it. */
function countryName(code: string): string {
  try {
    return new Intl.DisplayNames(["en"], { type: "region" }).of(code) ?? code;
  } catch {
    return code;
  }
}

const COLUMNS: Column<SessionOut>[] = [
  {
    key: "name",
    header: "Person",
    render: (s) => (
      <>
        {s.name}
        <span className="ga-sub">{s.isOwner ? `Owner, ${s.email}` : s.email}</span>
      </>
    ),
  },
  {
    key: "device",
    header: "Device",
    render: (s) => (
      <>
        {s.device}
        {s.country ? <span className="ga-sub">{countryName(s.country)}</span> : null}
      </>
    ),
  },
  { key: "startedAt", header: "Signed in", render: (s) => <DateTimeText value={s.startedAt} timeZone={VIEWER_ZONE} /> },
  { key: "lastSeenAt", header: "Last activity", render: (s) => <DateTimeText value={s.lastSeenAt} timeZone={VIEWER_ZONE} /> },
  {
    key: "status",
    header: "Status",
    render: (s) =>
      s.current ? (
        <Status tone="run">This device</Status>
      ) : s.status === "active" ? (
        <Status tone="ok">Signed in</Status>
      ) : (
        <Status>Ended</Status>
      ),
  },
];

/** Who is signed in (031 T2; FR-031-03 to 05): end a session when a phone is lost. */
export function SessionsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const load = useCallback(
    (q: Query, signal: AbortSignal) => unwrap(listSessionsApiPlatformSessionsGet({ client, signal, query: q })),
    [client],
  );
  const { query, data, loading, error, reload, filter, setPage, reset } = usePagedList(START, load);
  const [filterKey, setFilterKey] = useState(0);
  const [ending, setEnding] = useState<{ session: SessionOut; all: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  async function end() {
    if (!ending) return;
    const { session, all } = ending;
    setBusy(true);
    try {
      if (all) {
        await unwrap(endUserSessionsApiPlatformUsersUserIdSessionsEndPost({ client, path: { user_id: session.userId } }));
      } else {
        await unwrap(endSessionApiPlatformSessionsSessionIdEndPost({ client, path: { session_id: session.id } }));
      }
      toast.show({ message: all ? `${session.name} is signed out everywhere` : "Session ended", tone: "success" });
      reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
      setEnding(null);
    }
  }

  const you = ending && ending.session.current && !ending.all ? " This is the device you are using now." : "";
  return (
    <>
      <PageHeader
        title="Who is signed in"
        description="End a session if a phone is lost or something looks wrong."
        actions={<Link to="/configuration/governance">Sign-in rules</Link>}
      />
      {error ? (
        <ErrorPanel title="Could not load sessions" message={error.message} onRetry={reload} />
      ) : (
        <DataTable
          caption="Who is signed in"
          columns={COLUMNS}
          rows={data?.items ?? []}
          getRowId={(s) => s.id}
          rowName={(s) => `${s.name}, ${s.device}`}
          page={query.page}
          size={query.size}
          total={data?.total ?? 0}
          loading={loading}
          onChange={({ page, size }) => setPage(page, size)}
          emptyState={<EmptyState title="No sessions found" description="Change the search or the status." />}
          filters={
            <FilterBar
              resultCount={data?.total}
              resultLabel={(n) => `${n} ${n === 1 ? "session" : "sessions"}`}
              activeCount={[query.search, query.status !== "active"].filter(Boolean).length}
              onClear={() => {
                setFilterKey((k) => k + 1);
                reset();
              }}
              search={
                <SearchBox
                  key={`search-${filterKey}`}
                  label="Search by person or device"
                  onSearch={(search) => filter({ search })}
                />
              }
            >
              <Switch
                label="Status"
                options={[
                  { value: "active", label: "Signed in" },
                  { value: "ended", label: "Ended" },
                  { value: "all", label: "All" },
                ]}
                value={query.status}
                onChange={(status) => filter({ status: status as Shown })}
              />
            </FilterBar>
          }
          rowActions={(s) =>
            s.canEnd ? (
              <>
                <Button size="sm" onClick={() => setEnding({ session: s, all: false })}>
                  End this session
                </Button>
                <Button size="sm" variant="danger" onClick={() => setEnding({ session: s, all: true })}>
                  Sign out everywhere
                </Button>
              </>
            ) : null
          }
        />
      )}
      <ConfirmDialog
        open={ending !== null}
        title={ending?.all ? `Sign ${ending.session.name} out everywhere?` : "End this session?"}
        message={
          ending
            ? `${ending.all ? "Every device they use" : `${ending.session.device}, used by ${ending.session.name},`} must sign in again. It can take up to 5 minutes to stop working in every part of GetAudits. Work not yet sent from the device may be lost.${you}`
            : ""
        }
        confirmLabel={ending?.all ? "Sign out everywhere" : "End session"}
        tone="danger"
        busy={busy}
        onCancel={() => setEnding(null)}
        onConfirm={() => void end()}
      />
    </>
  );
}
