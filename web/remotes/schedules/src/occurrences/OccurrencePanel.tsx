import { useCan, useHost } from "@getaudits/host-contract";
import {
  Button,
  DateTimeText,
  Dialog,
  ErrorPanel,
  SelectField,
  SidePanel,
  Spinner,
  TextArea,
  TextField,
  useToast,
} from "@getaudits/ui-kit";
import { useEffect, useState, type FormEvent } from "react";
import { Link } from "react-router";
import { usePlatformClient, useSchedulesClient } from "../api/client";
import { problemOf } from "../api/errors";
import type { ActivityOut, OccurrenceOut, Person, ScheduleOut } from "../api/generated/schedules/types.gen";
import { ACTIONS } from "../features";
import { PickGroup } from "../wizard/PickGroup";
import { getSchedule } from "../wizard/wizardApi";
import { openAuditHref, startAuditHref } from "./auditLinks";
import { loadPeople } from "./peopleApi";
import {
  actionLabel,
  CHANGEABLE,
  editOccurrence,
  getOccurrence,
  lockOccurrence,
  occurrenceActivity,
  reassignOccurrence,
  skipOccurrence,
  zoneDateTime,
} from "./actionsApi";
import { STATUS_LABEL } from "./occurrencesApi";

type Dialogs = "skip" | "reassign" | "edit" | null;

export type OccurrencePanelProps = {
  /** The occurrence from the list; from the calendar only its id is known and it is loaded. */
  occurrence?: OccurrenceOut;
  occurrenceId: string;
  root: string;
  onClose: () => void;
  /** After a change: the list reloads and the panel shows the saved occurrence. */
  onChanged: (next: OccurrenceOut) => void;
};

const AUDIT_CREATE = "audit:portal:create";
const AUDIT_VIEW = "audit:portal:view";

/** One occurrence's details and the actions the user holds (FR-004-14 to 17, FR-004-12). */
export function OccurrencePanel({ occurrence, occurrenceId, root, onClose, onChanged }: OccurrencePanelProps) {
  const client = useSchedulesClient();
  const [loaded, setLoaded] = useState<OccurrenceOut | null>(occurrence ?? null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (occurrence) {
      setLoaded(occurrence);
      return;
    }
    const abort = new AbortController();
    getOccurrence(client, occurrenceId, abort.signal).then(setLoaded, (err: unknown) => {
      if (!abort.signal.aborted) setError(problemOf(err).message);
    });
    return () => abort.abort();
  }, [client, occurrence, occurrenceId]);
  if (error) {
    return (
      <SidePanel title="Occurrence" onClose={onClose}>
        <ErrorPanel title="Could not open the occurrence" message={error} />
      </SidePanel>
    );
  }
  if (!loaded) {
    return (
      <SidePanel title="Occurrence" onClose={onClose}>
        <Spinner label="Loading the occurrence" />
      </SidePanel>
    );
  }
  return <OccurrenceDetails occurrence={loaded} root={root} onClose={onClose} onChanged={onChanged} />;
}

function OccurrenceDetails({
  occurrence: o,
  root,
  onClose,
  onChanged,
}: {
  occurrence: OccurrenceOut;
  root: string;
  onClose: () => void;
  onChanged: (next: OccurrenceOut) => void;
}) {
  const client = useSchedulesClient();
  const toast = useToast();
  const canEdit = useCan(ACTIONS.edit);
  const canSkip = useCan(ACTIONS.skip);
  const canLock = useCan(ACTIONS.lock);
  const canReassign = useCan(ACTIONS.reassign);
  // Starting and opening audits belong to the audits module (005 FR-005-06).
  const canStartAudit = useCan(AUDIT_CREATE);
  const canViewAudit = useCan(AUDIT_VIEW);
  const { session } = useHost();
  const startHref = canStartAudit ? startAuditHref(o, session.userId) : null;
  const openHref = canViewAudit ? openAuditHref(o) : null;
  const [dialog, setDialog] = useState<Dialogs>(null);
  const [busy, setBusy] = useState(false);
  const [activity, setActivity] = useState<ActivityOut[] | null>(null);
  const [activityError, setActivityError] = useState<string | null>(null);
  const [showActivity, setShowActivity] = useState(false);
  const changeable = CHANGEABLE.has(o.status);

  useEffect(() => {
    if (!showActivity) return;
    const abort = new AbortController();
    setActivity(null);
    setActivityError(null);
    occurrenceActivity(client, o.id, abort.signal).then(setActivity, (err: unknown) => {
      if (!abort.signal.aborted) setActivityError(problemOf(err).message);
    });
    return () => abort.abort();
  }, [showActivity, client, o.id, o.locked, o.status, o.edited]);

  const done = (next: OccurrenceOut, message: string) => {
    setDialog(null);
    toast.show({ message, tone: "success" });
    onChanged(next);
  };

  const toggleLock = async () => {
    setBusy(true);
    try {
      const next = await lockOccurrence(client, o.id, !o.locked);
      done(next, next.locked ? "Occurrence locked" : "Occurrence unlocked");
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    } finally {
      setBusy(false);
    }
  };

  return (
    <SidePanel title={o.title} onClose={onClose}>
      <dl className="ga-schedules-wizard__summary">
        <dt>Status</dt>
        <dd>{STATUS_LABEL[o.status]}</dd>
        <dt>Window</dt>
        <dd>
          <DateTimeText value={o.startsAt} timeZone={o.timeZone} /> to <DateTimeText value={o.endsAt} timeZone={o.timeZone} />
        </dd>
        <dt>Location</dt>
        <dd>{o.locationName}</dd>
        <dt>Checklist</dt>
        <dd>{o.checklistName}</dd>
        <dt>Assignees</dt>
        <dd>{o.assignees.map((a) => a.name).join(", ") || "None"}</dd>
        <dt>Locked to its window</dt>
        <dd>{o.locked ? "Yes" : "No"}</dd>
        {o.skipReason ? (
          <>
            <dt>Skip reason</dt>
            <dd>{o.skipReason}</dd>
          </>
        ) : null}
      </dl>
      <div className="ga-schedules-toolbar">
        {startHref ? <Link to={startHref}>Start audit</Link> : null}
        {openHref ? <Link to={openHref}>Open audit</Link> : null}
        <Link to={`${root}${o.scheduleId}`}>View schedule</Link>
        {changeable && canEdit ? (
          <>
            <Button variant="secondary" onClick={() => setDialog("edit")}>
              Edit this event
            </Button>
            <Link to={`${root}occurrences/${o.id}/split`}>Edit this and following events</Link>
          </>
        ) : null}
        {changeable && canReassign ? (
          <Button variant="secondary" onClick={() => setDialog("reassign")}>
            Reassign
          </Button>
        ) : null}
        {changeable && canSkip ? (
          <Button variant="secondary" onClick={() => setDialog("skip")}>
            Skip
          </Button>
        ) : null}
        {changeable && canLock ? (
          <Button variant="secondary" onClick={toggleLock} loading={busy}>
            {o.locked ? "Unlock" : "Lock"}
          </Button>
        ) : null}
      </div>
      {showActivity ? (
        <ActivityList label="Occurrence activity" items={activity} error={activityError} />
      ) : (
        <Button variant="ghost" onClick={() => setShowActivity(true)}>
          Show activity
        </Button>
      )}
      {dialog === "skip" ? <SkipDialog occurrence={o} onClose={() => setDialog(null)} onDone={done} /> : null}
      {dialog === "reassign" ? <ReassignDialog occurrence={o} onClose={() => setDialog(null)} onDone={done} /> : null}
      {dialog === "edit" ? <EditDialog occurrence={o} onClose={() => setDialog(null)} onDone={done} /> : null}
    </SidePanel>
  );
}

/** A change log with who made each change and when, newest first (FR-004-12). */
export function ActivityList({ label, items, error }: { label: string; items: ActivityOut[] | null; error: string | null }) {
  const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
  if (error) return <ErrorPanel title="Could not load the activity" message={error} />;
  if (!items) return <Spinner label="Loading activity" />;
  if (items.length === 0) return <p>No activity yet.</p>;
  return (
    <ul aria-label={label} className="ga-schedules-activity">
      {items.map((a) => (
        <li key={a.id}>
          {actionLabel(a.action)} by {a.userName ?? (a.userId ? "a user" : "the system")},{" "}
          <DateTimeText value={a.at} timeZone={zone} />
          {a.action === "skip" && typeof a.after?.skipReason === "string" ? `: ${a.after.skipReason}` : ""}
        </li>
      ))}
    </ul>
  );
}

type DialogProps = {
  occurrence: OccurrenceOut;
  onClose: () => void;
  onDone: (next: OccurrenceOut, message: string) => void;
};

function SkipDialog({ occurrence, onClose, onDone }: DialogProps) {
  const client = useSchedulesClient();
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const submit = async (e?: FormEvent) => {
    e?.preventDefault();
    if (!reason.trim()) {
      setError("Enter a reason");
      return;
    }
    setBusy(true);
    try {
      onDone(await skipOccurrence(client, occurrence.id, reason.trim()), "Occurrence skipped");
    } catch (err) {
      setError(problemOf(err).message);
      setBusy(false);
    }
  };
  return (
    <Dialog
      open
      title="Skip occurrence"
      onClose={onClose}
      dismissDisabled={busy}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={() => void submit()} loading={busy}>
            Skip occurrence
          </Button>
        </>
      }
    >
      <form onSubmit={submit}>
        <TextArea
          label="Reason"
          required
          maxLength={500}
          value={reason}
          error={error ?? undefined}
          onChange={(e) => {
            setReason(e.target.value);
            setError(null);
          }}
        />
      </form>
    </Dialog>
  );
}

function ReassignDialog({ occurrence, onClose, onDone }: DialogProps) {
  const client = useSchedulesClient();
  const platform = usePlatformClient();
  const [people, setPeople] = useState<Person[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [chosen, setChosen] = useState<string[]>(occurrence.assignees.map((a) => a.id));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    loadPeople(platform, occurrence.companyId, abort.signal).then(
      (list) => {
        // Current assignees stay pickable even if the list no longer offers them.
        const known = new Set(list.map((p) => p.id));
        setPeople([...list, ...occurrence.assignees.filter((a) => !known.has(a.id))]);
      },
      (err: unknown) => {
        if (!abort.signal.aborted) setLoadError(problemOf(err).message);
      },
    );
    return () => abort.abort();
  }, [platform, occurrence]);
  const submit = async () => {
    const picked = (people ?? []).filter((p) => chosen.includes(p.id)).map((p) => ({ id: p.id, name: p.name }));
    if (picked.length === 0) {
      setError("Choose at least one person");
      return;
    }
    setBusy(true);
    try {
      onDone(await reassignOccurrence(client, occurrence.id, picked), "Occurrence reassigned");
    } catch (err) {
      setError(problemOf(err).message);
      setBusy(false);
    }
  };
  return (
    <Dialog
      open
      title="Reassign occurrence"
      onClose={onClose}
      dismissDisabled={busy}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={() => void submit()} loading={busy} disabled={!people}>
            Reassign
          </Button>
        </>
      }
    >
      {loadError ? <ErrorPanel title="Could not load people" message={loadError} /> : null}
      {!people && !loadError ? <Spinner label="Loading people" /> : null}
      {people ? (
        <PickGroup
          legend="People"
          options={people.map((p) => ({ id: p.id, label: p.name }))}
          selected={chosen}
          onChange={(ids) => {
            setChosen(ids);
            setError(null);
          }}
          empty="Nobody can be assigned."
          error={error ?? undefined}
        />
      ) : null}
    </Dialog>
  );
}

function EditDialog({ occurrence, onClose, onDone }: DialogProps) {
  const client = useSchedulesClient();
  const start = zoneDateTime(occurrence.startsAt, occurrence.timeZone);
  const minutes = Math.round((Date.parse(occurrence.endsAt) - Date.parse(occurrence.startsAt)) / 60000);
  const [date, setDate] = useState(start.date);
  const [time, setTime] = useState(start.time);
  const [duration, setDuration] = useState(String(minutes));
  const [checklistId, setChecklistId] = useState(occurrence.checklistId);
  const [assignees, setAssignees] = useState<string[]>(occurrence.assignees.map((a) => a.id));
  const [owner, setOwner] = useState<ScheduleOut | null>(null);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    getSchedule(client, occurrence.scheduleId, abort.signal).then(setOwner, () => {
      // Without the schedule only the current checklist and assignees are offered.
    });
    return () => abort.abort();
  }, [client, occurrence.scheduleId]);
  const checklists = owner?.resolved.checklists ?? [{ id: occurrence.checklistId, name: occurrence.checklistName }];
  const known = new Map<string, Person>();
  for (const p of [...(owner?.resolved.assignees ?? []), ...occurrence.assignees]) known.set(p.id, p);
  const people = [...known.values()];

  const submit = async () => {
    const e: Record<string, string> = {};
    const n = Number(duration);
    if (!date) e.date = "Choose a date";
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) e.time = "Enter a time as HH:MM";
    if (!Number.isInteger(n) || n < 15 || n > 10080) e.duration = "Enter a duration from 15 minutes to 7 days";
    if (assignees.length === 0) e.assignees = "Choose at least one person";
    setErrors(e);
    if (Object.keys(e).length) return;
    setBusy(true);
    try {
      const next = await editOccurrence(client, occurrence.id, {
        date,
        startTime: time,
        durationMinutes: n,
        checklistId,
        assignees: people.filter((p) => assignees.includes(p.id)).map((p) => ({ id: p.id, name: p.name })),
      });
      onDone(next, "Occurrence updated");
    } catch (err) {
      setErrors({ form: problemOf(err).message });
      setBusy(false);
    }
  };
  return (
    <Dialog
      open
      title="Edit this event"
      description={`Times are in ${occurrence.timeZone}, the location's time zone.`}
      onClose={onClose}
      dismissDisabled={busy}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={() => void submit()} loading={busy}>
            Save
          </Button>
        </>
      }
    >
      {errors.form ? (
        <p role="alert" className="ga-field__error">
          {errors.form}
        </p>
      ) : null}
      <TextField label="Date" type="date" required value={date} error={errors.date} onChange={(e) => setDate(e.target.value)} />
      <TextField
        label="Start time"
        hint="24-hour clock, HH:MM."
        required
        inputMode="numeric"
        value={time}
        error={errors.time}
        onChange={(e) => setTime(e.target.value)}
      />
      <TextField
        label="Duration (minutes)"
        type="number"
        min={15}
        max={10080}
        required
        value={duration}
        error={errors.duration}
        onChange={(e) => setDuration(e.target.value)}
      />
      <SelectField
        label="Checklist"
        value={checklistId}
        options={checklists.map((c) => ({ value: c.id, label: c.name }))}
        onChange={(e) => setChecklistId(e.target.value)}
      />
      <PickGroup
        legend="Assignees"
        options={people.map((p) => ({ id: p.id, label: p.name }))}
        selected={assignees}
        onChange={setAssignees}
        empty="Nobody can be assigned."
        error={errors.assignees}
      />
    </Dialog>
  );
}
