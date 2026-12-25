import { useCan } from "@getaudits/host-contract";
import {
  Button,
  ConfirmDialog,
  DataTable,
  EmptyState,
  ErrorPanel,
  FilterBar,
  FilterSelect,
  formatDate,
  PageHeader,
  SearchBox,
  Spinner,
  useToast,
  type Column,
  type TableQuery,
} from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router";
import { useActionsClient, usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { SCHEDULES } from "../features";
import { PAGE_SIZES } from "../list/actionsApi";
import { Tabs } from "@getaudits/ui-kit";
import { usePagedList } from "../shared/usePagedList";
import { ScheduleDialog } from "./ScheduleDialog";
import "./schedules.css";
import {
  FREQUENCY_LABEL,
  listSchedules,
  loadSchedulePicks,
  monthOf,
  scheduleCalendar,
  scheduleSummary,
  setScheduleArchived,
  shiftMonth,
  today,
  type ActionScheduleOut,
  type Frequency,
  type ScheduleCalendarOut,
  type ScheduleQuery,
  type SchedulePicks,
  type ScheduleSummaryOut,
} from "./schedulesApi";

type Tab = "list" | "calendar" | "summary" | "archived";

const TABS: { key: Tab; label: string }[] = [
  { key: "list", label: "List" },
  { key: "calendar", label: "Calendar" },
  { key: "summary", label: "Summary" },
  { key: "archived", label: "Archived" },
];

const INITIAL: ScheduleQuery = { status: "active", search: "", frequency: "", locationId: "", page: 1, size: 25 };

const SKIPPED: Record<string, string> = { configuration_archived: "Not raised: its configuration was archived" };

function Loaded<T>({ load, label, children }: { load: (signal: AbortSignal) => Promise<T>; label: string; children: (data: T) => React.ReactNode }) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setData(null);
    load(controller.signal).then(setData, (err: unknown) => {
      if (!isAbort(err)) setError(problemOf(err));
    });
    return () => controller.abort();
  }, [load, attempt]);
  if (error) return <ErrorPanel title={`Could not load the ${label}`} message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />;
  if (data === null) return <Spinner label={`Loading the ${label}`} />;
  return <>{children(data)}</>;
}

function Summary() {
  const client = useActionsClient();
  const load = useCallback((signal: AbortSignal) => scheduleSummary(client, signal), [client]);
  return (
    <Loaded load={load} label="summary">
      {(s: ScheduleSummaryOut) => (
        <dl className="ga-schedule-summary" aria-label="Action schedules summary">
          {(
            [
              ["Active schedules", s.active],
              ["Archived schedules", s.archived],
              ["Daily", s.daily],
              ["Weekly", s.weekly],
              ["Monthly", s.monthly],
              ["Due in the next 7 days", s.dueNext7Days],
              ["Actions raised in the last 30 days", s.raisedLast30Days],
              ["Open actions from schedules", s.openFromSchedules],
              ["Overdue actions from schedules", s.overdueFromSchedules],
            ] as const
          ).map(([term, value]) => (
            <div key={term}>
              <dt>{term}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      )}
    </Loaded>
  );
}

function Calendar({ root }: { root: string }) {
  const client = useActionsClient();
  const [month, setMonth] = useState(() => monthOf(today()).from);
  const { from, to } = monthOf(month);
  const load = useCallback((signal: AbortSignal) => scheduleCalendar(client, from, to, signal), [client, from, to]);
  const title = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric", timeZone: "UTC" }).format(new Date(`${from}T12:00:00Z`));
  return (
    <section aria-label="Calendar">
      <div className="ga-schedule-month">
        <Button size="sm" variant="secondary" onClick={() => setMonth(shiftMonth(month, -1))}>
          Previous month
        </Button>
        <h2 aria-live="polite">{title}</h2>
        <Button size="sm" variant="secondary" onClick={() => setMonth(shiftMonth(month, 1))}>
          Next month
        </Button>
      </div>
      <Loaded load={load} label="calendar">
        {(c: ScheduleCalendarOut) =>
          c.items.length === 0 ? (
            <EmptyState title="Nothing is due this month" />
          ) : (
            <table className="ga-table">
              <caption>Due dates in {title}</caption>
              <thead>
                <tr>
                  <th scope="col">Due</th>
                  <th scope="col">Schedule</th>
                  <th scope="col">Location</th>
                  <th scope="col">Action</th>
                </tr>
              </thead>
              <tbody>
                {c.items.map((o) => (
                  <tr key={`${o.scheduleId}-${o.dueDate}`}>
                    <td>{formatDate(o.dueDate)}</td>
                    <td>{o.title}</td>
                    <td>{o.locationName}</td>
                    <td>
                      {o.actionId ? (
                        <Link to={`${root}${o.actionId}`}>
                          {o.actionNumber ?? "Open action"}
                          {o.actionStatus ? ` (${o.actionStatus.replace("_", " ")})` : ""}
                        </Link>
                      ) : o.skipped ? (
                        (SKIPPED[o.skipped] ?? "Not raised")
                      ) : (
                        "To be raised"
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )
        }
      </Loaded>
    </section>
  );
}

/** Action schedules: list, calendar, summary and archived ones (FR-009-29, FR-009-30). */
export function SchedulesPage({ root }: { root: string }) {
  const client = useActionsClient();
  const platform = usePlatformClient();
  const toast = useToast();
  const canCreate = useCan(SCHEDULES.create);
  const canEdit = useCan(SCHEDULES.edit);
  const canArchive = useCan(SCHEDULES.archive);
  const [tab, setTab] = useState<Tab>("list");
  const load = useCallback((q: ScheduleQuery, signal: AbortSignal) => listSchedules(client, q, signal), [client]);
  const { query, data, loading, error, reload, filter, setPage } = usePagedList(INITIAL, load);
  const [picks, setPicks] = useState<SchedulePicks | null>(null);
  const [picksError, setPicksError] = useState<ApiProblem | null>(null);
  const [editing, setEditing] = useState<{ schedule: ActionScheduleOut | null } | null>(null);
  const [move, setMove] = useState<{ schedule: ActionScheduleOut; archive: boolean } | null>(null);
  const [busy, setBusy] = useState(false);

  async function openEditor(schedule: ActionScheduleOut | null) {
    setPicksError(null);
    if (picks) return setEditing({ schedule });
    const controller = new AbortController();
    try {
      setPicks(await loadSchedulePicks({ actions: client, platform }, controller.signal));
      setEditing({ schedule });
    } catch (err) {
      setPicksError(problemOf(err));
    }
  }

  function changeTab(next: Tab) {
    setTab(next);
    if (next === "archived") filter({ status: "archived" });
    else if (next === "list") filter({ status: "active" });
  }

  async function confirm() {
    if (!move) return;
    setBusy(true);
    try {
      const saved = await setScheduleArchived(client, move.schedule.id, move.archive);
      toast.show({ tone: "success", message: `${saved.title} ${move.archive ? "archived" : "restored"}` });
      setMove(null);
      reload();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setBusy(false);
    }
  }

  const columns: Column<ActionScheduleOut>[] = [
    {
      key: "title",
      header: "Action",
      render: (s) => (
        <>
          {s.title}
          <span className="ga-sub">{s.locationName}</span>
        </>
      ),
    },
    { key: "pattern", header: "Repeats", render: (s) => s.pattern },
    { key: "next", header: "Next due", render: (s) => (s.status === "archived" ? "Archived" : s.nextDue ? formatDate(s.nextDue) : "Ended") },
    { key: "assignees", header: "Assignees", render: (s) => (s.assignees.length ? s.assignees.map((a) => a.name).join(", ") : "By assignee rules") },
    { key: "configuration", header: "Configuration", render: (s) => s.configurationName },
    { key: "priority", header: "Priority", render: (s) => s.priorityLabel ?? "Default" },
    { key: "raised", header: "Raised", render: (s) => (s.lastRaisedFor ? `${s.raisedCount}, last for ${formatDate(s.lastRaisedFor)}` : String(s.raisedCount)) },
  ];

  return (
    <>
      <PageHeader
        title="Action schedules"
        description="Tasks that come round again. One action is raised for each due date."
        actions={canCreate ? <Button variant="primary" className="ga-button--add" onClick={() => void openEditor(null)}>Add task schedule</Button> : null}
      />
      {picksError ? <ErrorPanel title="Could not load the lists to choose from" message={picksError.message} code={picksError.code} /> : null}
      <Tabs variant="segmented" label="Action schedules" idPrefix="schedules" tabs={TABS} value={tab} onChange={changeTab} />
      <div id="schedules-panel" role="tabpanel" aria-labelledby={`schedules-tab-${tab}`}>
        {tab === "summary" ? (
          <Summary />
        ) : tab === "calendar" ? (
          <Calendar root={root} />
        ) : (
          <>
            {error ? (
              <ErrorPanel title="Could not load action schedules" message={error.message} code={error.code} onRetry={reload} />
            ) : (
              <DataTable
                caption={tab === "archived" ? "Archived action schedules" : "Action schedules"}
                columns={columns}
                rows={data?.items ?? []}
                getRowId={(s) => s.id}
                page={query.page}
                size={query.size}
                total={data?.total ?? 0}
                sizeOptions={PAGE_SIZES}
                onChange={(t: TableQuery) => setPage(t.page, t.size)}
                loading={loading}
                emptyState={<EmptyState title={query.search || query.frequency ? "No schedules match" : tab === "archived" ? "No archived schedules" : "No action schedules yet"} />}
                filters={
                  <FilterBar
                    resultCount={data?.total}
                    resultLabel={(n) => `${n} ${n === 1 ? "schedule" : "schedules"}`}
                    search={<SearchBox label="Search schedules" placeholder="Title or location" onSearch={(search) => filter({ search })} />}
                  >
                      <FilterSelect
                        label="Frequency"
                        value={query.frequency}
                        options={[{ value: "", label: "Any" }, ...(Object.keys(FREQUENCY_LABEL) as Frequency[]).map((f) => ({ value: f, label: FREQUENCY_LABEL[f] }))]}
                        onChange={(e) => filter({ frequency: e.target.value as Frequency | "" })}
                      />
                  </FilterBar>
                }
                rowActions={(s) =>
                  s.status === "archived" ? (
                    canArchive ? (
                      <Button size="sm" variant="secondary" aria-label={`Restore ${s.title}`} onClick={() => setMove({ schedule: s, archive: false })}>
                        Restore
                      </Button>
                    ) : null
                  ) : (
                    <>
                      {canEdit ? (
                        <Button size="sm" variant="secondary" aria-label={`Change ${s.title}`} onClick={() => void openEditor(s)}>
                          Change
                        </Button>
                      ) : null}
                      {canArchive ? (
                        <Button size="sm" variant="secondary" aria-label={`Archive ${s.title}`} onClick={() => setMove({ schedule: s, archive: true })}>
                          Archive
                        </Button>
                      ) : null}
                    </>
                  )
                }
              />
            )}
          </>
        )}
      </div>
      {editing && picks ? (
        <ScheduleDialog
          schedule={editing.schedule}
          picks={picks}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            reload();
          }}
        />
      ) : null}
      {move ? (
        <ConfirmDialog
          open
          title={`${move.archive ? "Archive" : "Restore"} ${move.schedule.title}?`}
          message={move.archive ? "No more actions are raised from it. Actions already raised stay." : "Actions are raised again from the next due date."}
          confirmLabel={move.archive ? "Archive" : "Restore"}
          tone={move.archive ? "danger" : "primary"}
          busy={busy}
          onConfirm={() => void confirm()}
          onCancel={() => setMove(null)}
        />
      ) : null}
    </>
  );
}
