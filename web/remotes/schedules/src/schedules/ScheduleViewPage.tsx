import { useCan } from "@getaudits/host-contract";
import {
  Button,
  ConfirmDialog,
  DateTimeText,
  EmptyState,
  ErrorPanel,
  PageHeader,
  Pagination,
  Spinner,
  Status,
  useToast,
} from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useSchedulesClient } from "../api/client";
import { problemOf } from "../api/errors";
import type { ActivityOut, ScheduleOut } from "../api/generated/schedules/types.gen";
import { ACTIONS } from "../features";
import { archiveSchedule, restoreSchedule, scheduleActivity } from "../occurrences/actionsApi";
import { ActivityList } from "../occurrences/OccurrencePanel";
import { defaultRange, frequencyText, localParts, scheduleDates, STATUS_LABEL, type OccurrencePage } from "../occurrences/occurrencesApi";
import { getSchedule } from "../wizard/wizardApi";
import { LEAD_TIMES, MONTHS, ORDINALS, WEEKDAYS, windowEnd } from "../wizard/wizardModel";

const LOCAL_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone;

function lead(minutes: number): string {
  return LEAD_TIMES.find((l) => l.value === minutes)?.label ?? `${minutes} minutes`;
}

/** How the rule repeats, in words: "Every 2 weeks on Monday, Thursday". */
export function ruleText(s: ScheduleOut): string {
  const r = s.rule;
  const base = frequencyText(r.kind, r.interval ?? 1);
  if (r.kind === "weekly") return `${base} on ${(r.weekdays ?? []).map((d) => WEEKDAYS[d]).join(", ")}`;
  if (r.kind === "monthly" && r.nth != null) {
    const which = ORDINALS.find((o) => o.value === r.nth)?.label.toLowerCase() ?? "";
    return `${base} on the ${which} ${WEEKDAYS[r.weekday ?? 0]}`;
  }
  if (r.kind === "monthly") return `${base} on day ${r.monthDay}`;
  if (r.kind === "yearly" && r.month) return `${base} on ${r.monthDay} ${MONTHS[r.month - 1]}`;
  return base;
}

function endText(s: ScheduleOut): string {
  if (s.rule.kind === "once") return "After one date";
  if (s.rule.end === "until") return `On ${s.rule.until}`;
  if (s.rule.end === "count") return `After ${s.rule.count} dates`;
  return "Never";
}

const DATE_TONES = { in_progress: "run", to_do: "quiet", due_soon: "wait", missed: "bad", completed: "ok", skipped: "quiet" } as const;

/** The days shown: a week back, so the last results are there, and three months on. */
function dateRange(): { from: string; to: string } {
  const day = (offset: number) => {
    const d = new Date();
    d.setDate(d.getDate() + offset);
    return defaultRange(d).from;
  };
  return { from: day(-7), to: day(90) };
}

/** The dates this schedule makes, with their results (023, the schedule wireframe). */
function ScheduleDates({ scheduleId }: { scheduleId: string }) {
  const client = useSchedulesClient();
  const [query, setQuery] = useState({ page: 1, size: 10 });
  const [range] = useState(dateRange);
  const [data, setData] = useState<OccurrencePage | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tries, setTries] = useState(0);
  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    scheduleDates(client, scheduleId, { ...query, ...range }, abort.signal).then(setData, (err: unknown) => {
      if (!abort.signal.aborted) setError(problemOf(err).message);
    });
    return () => abort.abort();
  }, [client, scheduleId, query, range, tries]);
  if (error) return <ErrorPanel title="Could not load the dates" message={error} onRetry={() => setTries((n) => n + 1)} />;
  if (!data) return <Spinner label="Loading the dates" />;
  if (data.total === 0) {
    return <EmptyState title="No dates near today" description="Dates from the last week to the next three months are listed here." />;
  }
  return (
    <>
      <table className="ga-table">
        <caption className="ga-visually-hidden">Dates of this schedule</caption>
        <thead>
          <tr>
            <th scope="col">Date</th>
            <th scope="col">Location</th>
            <th scope="col">Assignees</th>
            <th scope="col">Status</th>
          </tr>
        </thead>
        <tbody>
          {data.items.map((o) => {
            const starts = localParts(o.startsAt, o.timeZone);
            return (
              <tr key={o.id}>
                <td>{`${starts.date}, ${starts.time}`}</td>
                <td>{o.locationName}</td>
                <td>{o.assignees.map((p) => p.name).join(", ")}</td>
                <td>
                  <Status tone={DATE_TONES[o.status]}>{STATUS_LABEL[o.status]}</Status>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {data.total > query.size || query.page > 1 ? (
        <Pagination page={query.page} size={query.size} total={data.total} label="Pages of dates" onChange={(page, size) => setQuery({ page, size })} />
      ) : null}
    </>
  );
}

/** One schedule: what it makes, who and where, its activity, and archive or restore (FR-004-10, 12). */
export function ScheduleViewPage({ scheduleId, root }: { scheduleId: string; root: string }) {
  const client = useSchedulesClient();
  const toast = useToast();
  const canEdit = useCan(ACTIONS.edit);
  const canCreate = useCan(ACTIONS.create);
  const canArchive = useCan(ACTIONS.archive);
  const [schedule, setSchedule] = useState<ScheduleOut | null>(null);
  const [error, setError] = useState<{ message: string; code: string } | null>(null);
  const [activity, setActivity] = useState<ActivityOut[] | null>(null);
  const [activityError, setActivityError] = useState<string | null>(null);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [tries, setTries] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setError(null);
    getSchedule(client, scheduleId, abort.signal).then(setSchedule, (err: unknown) => {
      if (!abort.signal.aborted) setError(problemOf(err));
    });
    return () => abort.abort();
  }, [client, scheduleId, tries]);

  const status = schedule?.status;
  useEffect(() => {
    if (!status) return;
    const abort = new AbortController();
    setActivity(null);
    scheduleActivity(client, scheduleId, abort.signal).then(setActivity, (err: unknown) => {
      if (!abort.signal.aborted) setActivityError(problemOf(err).message);
    });
    return () => abort.abort();
  }, [client, scheduleId, status]);

  if (error) {
    return (
      <ErrorPanel title="Could not open the schedule" message={error.message} code={error.code} onRetry={() => setTries((n) => n + 1)} />
    );
  }
  if (!schedule) return <Spinner label="Loading schedule" />;

  const archived = schedule.status === "archived";
  const change = async (to: "archive" | "restore") => {
    setBusy(true);
    try {
      const next = to === "archive" ? await archiveSchedule(client, schedule.id) : await restoreSchedule(client, schedule.id);
      setSchedule(next);
      setConfirm(false);
      toast.show({ message: to === "archive" ? "Schedule archived" : "Schedule restored", tone: "success" });
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
    }
  };
  const resolved = schedule.resolved;

  return (
    <>
      <PageHeader
        title={schedule.title}
        description={archived ? "Archived. Its future occurrences are no longer listed." : `${ruleText(schedule)}, for ${schedule.companyName}.`}
        actions={
          <>
            {archived ? <Link to={`${root}archived`}>Archived schedules</Link> : null}
            {canCreate ? <Link to={`${root}${schedule.id}/clone`}>Clone</Link> : null}
            {canArchive && !archived ? <Button onClick={() => setConfirm(true)}>Archive</Button> : null}
            {canEdit && !archived ? (
              <Link className="ga-button ga-button--primary" to={`${root}${schedule.id}/edit`}>
                Edit
              </Link>
            ) : null}
            {canArchive && archived ? (
              <Button onClick={() => void change("restore")} loading={busy}>
                Restore
              </Button>
            ) : null}
          </>
        }
      />
      <div className="ga-schedules-view">
        <section aria-labelledby="ga-schedules-dates">
          <h2 id="ga-schedules-dates">Dates</h2>
          <ScheduleDates scheduleId={schedule.id} key={schedule.status} />
        </section>
        <div>
          <dl className="ga-schedules-view__facts">
            <dt>Category</dt>
            <dd>{schedule.category || "None"}</dd>
            {schedule.description ? (
              <>
                <dt>Description</dt>
                <dd>{schedule.description}</dd>
              </>
            ) : null}
            <dt>Repeats</dt>
            <dd>{ruleText(schedule)}</dd>
            <dt>Starts</dt>
            <dd>{schedule.rule.start}</dd>
            <dt>Ends</dt>
            <dd>{endText(schedule)}</dd>
            <dt>Window</dt>
            <dd>
              {schedule.startTime} to {windowEnd(schedule.startTime, schedule.durationMinutes)}, in each location's time zone
            </dd>
            <dt>Locations</dt>
            <dd>
              {(resolved.locations ?? []).map((x) => x.name).join(", ")}
            </dd>
            <dt>Checklists</dt>
            <dd>
              {(resolved.checklists ?? []).map((x) => x.name).join(", ")}
            </dd>
            <dt>Assignees</dt>
            <dd>
              {(resolved.assignees ?? []).map((p) => p.name).join(", ")} (
              {schedule.assigneeMode === "each" ? "one occurrence each" : "any of them"}
              {schedule.responsibleOnly ? ", only where responsible" : ""})
            </dd>
            <dt>Resolved on</dt>
            <dd>
              <DateTimeText value={schedule.updatedAt} timeZone={LOCAL_ZONE} />. Tags and departments are looked up again when the
              schedule is saved.
            </dd>
            <dt>Due soon</dt>
            <dd>{lead(schedule.dueSoonMinutes)} before start</dd>
            <dt>Reminders</dt>
            <dd>
              {[
                ...schedule.remindBeforeStartMinutes.map((m) => `${lead(m)} before start`),
                ...schedule.remindBeforeEndMinutes.map((m) => `${lead(m)} before the window ends`),
              ].join(", ") || "None"}
            </dd>
            <dt>Locked to the window</dt>
            <dd>{schedule.lockDefault ? "Yes" : "No"}</dd>
            <dt>Late start</dt>
            <dd>{schedule.lateMinutes ? `Up to ${lead(schedule.lateMinutes)} late` : "Not allowed"}</dd>
            <dt>Occurrences</dt>
            <dd>
              {schedule.occurrenceCount}, made up to {schedule.horizonUntil}
            </dd>
            <dt>Created by</dt>
            <dd>
              {schedule.createdByName}, <DateTimeText value={schedule.createdAt} timeZone={LOCAL_ZONE} />
            </dd>
          </dl>
          <h2>Activity</h2>
          <ActivityList label="Schedule activity" items={activity} error={activityError} />
        </div>
      </div>
      <ConfirmDialog
        open={confirm}
        title="Archive schedule"
        message="Its future occurrences that have not started are removed from the lists. Started, completed, missed and skipped occurrences stay. You can restore it later."
        confirmLabel="Archive schedule"
        tone="danger"
        busy={busy}
        onConfirm={() => void change("archive")}
        onCancel={() => setConfirm(false)}
      />
    </>
  );
}
