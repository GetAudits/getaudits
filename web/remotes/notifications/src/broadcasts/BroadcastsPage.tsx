import { useHost } from "@getaudits/host-contract";
import { AddHere } from "@getaudits/ui-parts/add-here";
import { useGrowingPicks } from "../shared/useGrowingPicks";
import { Button, Dialog, ErrorPanel, FormErrors, SelectField, Status, TextArea, TextField, useToast, type StatusTone, type Column, type FormError } from "@getaudits/ui-kit";
import { useCallback, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import {
  archiveBroadcastApiNotificationsBroadcastsBroadcastIdArchivePost,
  createBroadcastApiNotificationsBroadcastsPost,
  editBroadcastApiNotificationsBroadcastsBroadcastIdPut,
  listBroadcastsApiNotificationsBroadcastsGet,
  restoreBroadcastApiNotificationsBroadcastsBroadcastIdRestorePost,
} from "../api/generated/notifications/sdk.gen";
import type { BroadcastIn, BroadcastOut } from "../api/generated/notifications/types.gen";
import { SETTINGS } from "../features";
import { ArchivableList } from "../shared/ArchivableList";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { asOptions, usePicks, type Picks } from "../shared/picks";
import { VIEWER_ZONE, When } from "../shared/When";

type Draft = { message: string; startsAt: string; endsAt: string; frequency: "once" | "daily"; roles: string[]; locationIds: string[] };
type Problems = Partial<Record<"message" | "startsAt" | "endsAt", string>>;

const pad = (n: number) => String(n).padStart(2, "0");

/** A UTC instant as the value of a `datetime-local` input, in the viewer's own time zone. */
export function toLocalInput(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** A `datetime-local` value, read in the viewer's time zone, as a UTC ISO instant; null if invalid. */
export function fromLocalInput(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null;
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

export function broadcastProblems(d: Draft): Problems {
  const out: Problems = {};
  if (!d.message.trim()) out.message = "Enter the message.";
  else if (d.message.trim().length > 500) out.message = "Use at most 500 characters.";
  const start = fromLocalInput(d.startsAt);
  const end = fromLocalInput(d.endsAt);
  if (!start) out.startsAt = "Enter the start date and time.";
  if (!end) out.endsAt = "Enter the end date and time.";
  else if (start && end <= start) out.endsAt = "The end must be after the start.";
  return out;
}

export function toBroadcastIn(d: Draft): BroadcastIn {
  return {
    message: d.message.trim(),
    startsAt: fromLocalInput(d.startsAt)!,
    endsAt: fromLocalInput(d.endsAt)!,
    frequency: d.frequency,
    audience: { roles: d.roles, locationIds: d.locationIds },
  };
}

function newDraft(): Draft {
  const start = new Date();
  start.setMinutes(0, 0, 0);
  start.setHours(start.getHours() + 1);
  const end = new Date(start.getTime() + 7 * 24 * 3600 * 1000);
  return { message: "", startsAt: toLocalInput(start.toISOString()), endsAt: toLocalInput(end.toISOString()), frequency: "once", roles: [], locationIds: [] };
}

function BroadcastDialog({ item, picks: loaded, onClose, onSaved }: { item: BroadcastOut | null; picks: Picks; onClose: () => void; onSaved: () => void }) {
  const client = useNotificationsClient();
  const toast = useToast();
  const host = useHost();
  const { picks, more } = useGrowingPicks(loaded);
  const [d, setD] = useState<Draft>(
    item
      ? { message: item.message, startsAt: toLocalInput(item.startsAt), endsAt: toLocalInput(item.endsAt), frequency: item.frequency === "daily" ? "daily" : "once", roles: [...(item.audience.roles ?? [])], locationIds: [...(item.audience.locationIds ?? [])] }
      : newDraft(),
  );
  const [problems, setProblems] = useState<Problems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    const found = broadcastProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    const body = toBroadcastIn(d);
    try {
      if (item) await unwrap(editBroadcastApiNotificationsBroadcastsBroadcastIdPut({ client, path: { broadcast_id: item.id }, body }));
      else await unwrap(createBroadcastApiNotificationsBroadcastsPost({ client, body }));
      toast.show({ tone: "success", message: item ? "Broadcast saved" : "Broadcast added" });
      onSaved();
    } catch (err) {
      const p = problemOf(err);
      if (p.code === "ends_before_start") setProblems({ endsAt: p.message });
      else setTopError(p.message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = [
    topError ? { message: topError } : null,
    problems.message ? { message: problems.message, field: "broadcast-message" } : null,
    problems.startsAt ? { message: problems.startsAt, field: "broadcast-start" } : null,
    problems.endsAt ? { message: problems.endsAt, field: "broadcast-end" } : null,
  ].filter((e): e is FormError => e !== null);

  return (
    <Dialog
      open
      size="lg"
      title={item ? "Change broadcast" : "Add broadcast"}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button loading={saving} onClick={() => void save()}>
            Save
          </Button>
        </>
      }
    >
      <FormErrors errors={errors} />
      <TextArea id="broadcast-message" label="Message" required rows={3} maxLength={500} value={d.message} error={problems.message} hint="Shown as a banner at the top of GetAudits." onChange={(e) => setD({ ...d, message: e.target.value })} />
      <TextField id="broadcast-start" label="Starts" type="datetime-local" required value={d.startsAt} error={problems.startsAt} hint={`Your time zone: ${VIEWER_ZONE}`} onChange={(e) => setD({ ...d, startsAt: e.target.value })} />
      <TextField id="broadcast-end" label="Ends" type="datetime-local" required value={d.endsAt} error={problems.endsAt} onChange={(e) => setD({ ...d, endsAt: e.target.value })} />
      <SelectField
        id="broadcast-frequency"
        label="Frequency"
        options={[
          { value: "once", label: "Once, until acknowledged" },
          { value: "daily", label: "Every day until it ends" },
        ]}
        value={d.frequency}
        onChange={(e) => setD({ ...d, frequency: e.target.value === "daily" ? "daily" : "once" })}
      />
      <fieldset className="ga-picklist">
        <legend>Audience (none chosen means everyone)</legend>
        <PickList legend="Roles" options={asOptions(picks.roles)} value={d.roles} onChange={(roles) => setD({ ...d, roles })} emptyText="No active roles." />
        <PickList
          legend="People at locations"
          options={picks.locations.map((l) => ({ id: l.id, label: l.name, hint: `${l.code}, ${l.companyName}` }))}
          value={d.locationIds}
          onChange={(locationIds) => setD({ ...d, locationIds })}
          emptyText="No locations in your access."
          add={
            <AddHere
              host={host}
              kind="location"
              onAdded={(item) => {
                more.location(item);
                setD((x) => ({ ...x, locationIds: [...x.locationIds, item.id] }));
              }}
            />
          }
        />
      </fieldset>
    </Dialog>
  );
}

const STATUS_TONE: Record<string, StatusTone> = { scheduled: "run", active: "ok" };
const STATUS_LABEL: Record<string, string> = { scheduled: "Scheduled", active: "Showing now", ended: "Ended", archived: "Archived" };

export function acknowledgedText(b: BroadcastOut): string {
  if (b.acknowledgedPercent === null || b.audienceSize === null) return `${b.acknowledged} acknowledged (audience size unavailable)`;
  return `${Math.round(b.acknowledgedPercent)}% (${b.acknowledged} of ${b.audienceSize})`;
}

/** Broadcasts: a banner message with dates, frequency, audience and acknowledgements (FR-006-39). */
export function BroadcastsPage() {
  const client = useNotificationsClient();
  const { picks, error: picksError, retry } = usePicks();
  const [editing, setEditing] = useState<{ item: BroadcastOut | null } | null>(null);
  const [version, setVersion] = useState(0);
  const load = useCallback(
    (archived: boolean, signal: AbortSignal) => unwrap(listBroadcastsApiNotificationsBroadcastsGet({ client, signal, query: { archived } })).then((r) => r.items),
    [client],
  );
  const columns: Column<BroadcastOut>[] = [
    { key: "message", header: "Message", render: (b) => b.message },
    { key: "starts", header: "Starts", render: (b) => <When value={b.startsAt} /> },
    { key: "ends", header: "Ends", render: (b) => <When value={b.endsAt} /> },
    { key: "frequency", header: "Frequency", render: (b) => (b.frequency === "daily" ? "Daily" : "Once") },
    { key: "audience", header: "Audience", render: (b) => (b.audience.roles?.length || b.audience.locationIds?.length ? `${b.audience.roles?.length ?? 0} roles, ${b.audience.locationIds?.length ?? 0} locations` : "Everyone") },
    { key: "ack", header: "Acknowledged", render: acknowledgedText },
    { key: "status", header: "Status", render: (b) => <Status tone={STATUS_TONE[b.status]}>{STATUS_LABEL[b.status] ?? b.status}</Status> },
  ];
  return (
    <>
      <ArchivableList
        title="Broadcasts"
        description="A message at the top of the screen for everyone, or for some."
        noun="broadcasts"
        addLabel="Add broadcast"
        actions={SETTINGS}
        load={load}
        columns={columns}
        archive={(id) => unwrap(archiveBroadcastApiNotificationsBroadcastsBroadcastIdArchivePost({ client, path: { broadcast_id: id } }))}
        restore={(id) => unwrap(restoreBroadcastApiNotificationsBroadcastsBroadcastIdRestorePost({ client, path: { broadcast_id: id } }))}
        onAdd={() => setEditing({ item: null })}
        onEdit={(b) => setEditing({ item: b })}
        version={version}
        ready={picks !== null}
        archiveMessage="The banner stops showing."
        restoreMessage="The banner shows again between its start and end."
        notice={picksError ? <ErrorPanel title="Could not load the lists to choose from" message={picksError.message} code={picksError.code} onRetry={retry} /> : null}
      />
      {editing && picks ? (
        <BroadcastDialog
          item={editing.item}
          picks={picks}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            setVersion((n) => n + 1);
          }}
        />
      ) : null}
    </>
  );
}
