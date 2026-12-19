import { useCan } from "@getaudits/host-contract";
import { Button, ConfirmDialog, DateTimeText, ErrorPanel, PageHeader, Spinner, useToast } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { Link } from "react-router";
import { useSchedulesClient } from "../api/client";
import { problemOf } from "../api/errors";
import type { ActivityOut, ScheduleOut } from "../api/generated/schedules/types.gen";
import { ACTIONS } from "../features";
import { archiveSchedule, restoreSchedule, scheduleActivity } from "../occurrences/actionsApi";
import { ActivityList } from "../occurrences/OccurrencePanel";
import { frequencyText } from "../occurrences/occurrencesApi";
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
        description={archived ? "Archived. Its future occurrences are no longer listed." : schedule.companyName}
        actions={
          <>
            <Link to={archived ? `${root}archived` : root}>Back</Link>
            {canEdit && !archived ? <Link to={`${root}${schedule.id}/edit`}>Edit</Link> : null}
            {canCreate ? <Link to={`${root}${schedule.id}/clone`}>Clone</Link> : null}
            {canArchive && !archived ? (
              <Button variant="danger" onClick={() => setConfirm(true)}>
                Archive
              </Button>
            ) : null}
            {canArchive && archived ? (
              <Button onClick={() => void change("restore")} loading={busy}>
                Restore
              </Button>
            ) : null}
          </>
        }
      />
      <dl className="ga-schedules-wizard__summary">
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
          <ul className="ga-schedules-inline">
            {(resolved.locations ?? []).map((l) => (
              <li key={l.id}>{l.name}</li>
            ))}
          </ul>
        </dd>
        <dt>Checklists</dt>
        <dd>
          <ul className="ga-schedules-inline">
            {(resolved.checklists ?? []).map((c) => (
              <li key={c.id}>{c.name}</li>
            ))}
          </ul>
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
