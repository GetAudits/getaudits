import { useCan } from "@getaudits/host-contract";
import { Button, EmptyState, PageHeader, SelectField, Status, TextArea, TextField, useToast } from "@getaudits/ui-kit";
import { useState } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf, unwrap } from "../api/errors";
import { addAnnouncementApiPlatformStaffAnnouncementsPost, announcementsApiPlatformStaffAnnouncementsGet, changeAnnouncementApiPlatformStaffAnnouncementsAnnouncementIdPut } from "../api/generated/sdk.gen";
import type { AnnouncementIn, AnnouncementOut } from "../api/generated/types.gen";
import { STAFF } from "../features";
import { FormDialog } from "../shared/FormDialog";
import { Loaded } from "../shared/Loaded";
import { useResource } from "../shared/useResource";
import { AUDIENCES, NEWS, options, When } from "../shared/words";

const STATE = { showing: ["ok", "Showing now"], scheduled: ["wait", "Scheduled"], ended: ["quiet", "Ended"] } as const;
const pad = (n: number) => String(n).padStart(2, "0");

/** An instant as a `datetime-local` field holds it, in the viewer's time zone. */
export function toField(value: string | Date): string {
  const d = new Date(value);
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

const toInstant = (field: string) => (field && !Number.isNaN(Date.parse(field)) ? new Date(field).toISOString() : null);
const asIn = ({ kind, title, body, audience, startsAt, endsAt }: AnnouncementOut): AnnouncementIn => ({ kind, title, body, audience, startsAt, endsAt });

/** Messages at the top of customers' screens (FR-027-12). */
export function AnnouncementsPage() {
  const client = usePlatformClient();
  const toast = useToast();
  const edit = useCan(STAFF.announce);
  const list = useResource((signal) => unwrap(announcementsApiPlatformStaffAnnouncementsGet({ client, signal })), "announcements");
  const [editing, setEditing] = useState<AnnouncementOut | "new" | null>(null);
  const [busy, setBusy] = useState(false);
  async function end(a: AnnouncementOut) {
    setBusy(true);
    try {
      await unwrap(changeAnnouncementApiPlatformStaffAnnouncementsAnnouncementIdPut({ client, path: { announcement_id: a.id }, body: { ...asIn(a), endsAt: new Date().toISOString() } }));
      toast.show({ message: "It no longer shows", tone: "success" });
      list.reload();
    } catch (err) {
      toast.show({ message: problemOf(err).message, tone: "error" });
    }
    setBusy(false);
  }
  return (
    <>
      <PageHeader
        title="Announcements"
        description="Tell customers what is new or what will be unavailable. It shows at the top of their screen."
        actions={
          edit ? (
            <Button variant="primary" className="ga-button--add" onClick={() => setEditing("new")}>
              New announcement
            </Button>
          ) : null
        }
      />
      <Loaded from={list} what="announcements">
        {({ items }) =>
          items.length ? (
            <ul className="sp-rows">
              {items.map((a) => (
                <li key={a.id}>
                  <div>
                    <strong>{a.title}</strong> <Status tone={STATE[a.state][0]}>{STATE[a.state][1]}</Status>
                    {a.body ? <p>{a.body}</p> : null}
                    <span className="sp-sub">
                      {NEWS[a.kind]}, to {AUDIENCES[a.audience].toLowerCase()}, <When value={a.startsAt} /> to <When value={a.endsAt} />
                    </span>
                  </div>
                  {edit ? (
                    <div className="sp-actions">
                      {a.state === "showing" ? (
                        <Button size="sm" disabled={busy} aria-label={`End now: ${a.title}`} onClick={() => void end(a)}>
                          End now
                        </Button>
                      ) : null}
                      <Button size="sm" aria-label={`Edit ${a.title}`} onClick={() => setEditing(a)}>
                        Edit
                      </Button>
                    </div>
                  ) : null}
                </li>
              ))}
            </ul>
          ) : (
            <EmptyState title="No announcements yet" />
          )
        }
      </Loaded>
      {editing ? (
        <AnnouncementDialog
          announcement={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => {
            toast.show({ message: "Announcement saved", tone: "success" });
            list.reload();
          }}
        />
      ) : null}
    </>
  );
}

function AnnouncementDialog({ announcement, onClose, onSaved }: { announcement: AnnouncementOut | null; onClose: () => void; onSaved: () => void }) {
  const client = usePlatformClient();
  const [draft, setDraft] = useState(() => {
    const now = Date.now();
    return {
      kind: announcement?.kind ?? ("new" as AnnouncementIn["kind"]),
      title: announcement?.title ?? "",
      body: announcement?.body ?? "",
      audience: announcement?.audience ?? ("everyone" as AnnouncementIn["audience"]),
      starts: toField(announcement?.startsAt ?? new Date(now)),
      ends: toField(announcement?.endsAt ?? new Date(now + 7 * 86_400_000)),
    };
  });
  const [checked, setChecked] = useState(false);
  const set = (patch: Partial<typeof draft>) => setDraft((d) => ({ ...d, ...patch }));
  const startsAt = toInstant(draft.starts);
  const endsAt = toInstant(draft.ends);
  const wrong = {
    title: draft.title.trim() ? undefined : "Write a title.",
    startsAt: startsAt ? undefined : "Choose when it starts.",
    endsAt: !endsAt ? "Choose when it ends." : startsAt && endsAt <= startsAt ? "It must end after it starts." : undefined,
  };
  async function save() {
    setChecked(true);
    if (wrong.title || !startsAt || !endsAt || wrong.endsAt) return false;
    const body: AnnouncementIn = { kind: draft.kind, title: draft.title.trim(), body: draft.body.trim(), audience: draft.audience, startsAt, endsAt };
    await unwrap(
      announcement
        ? changeAnnouncementApiPlatformStaffAnnouncementsAnnouncementIdPut({ client, path: { announcement_id: announcement.id }, body })
        : addAnnouncementApiPlatformStaffAnnouncementsPost({ client, body }),
    );
    onSaved();
  }
  return (
    <FormDialog title={announcement ? "Edit announcement" : "New announcement"} save="Save" onSave={save} onClose={onClose}>
      {(errorOf) => {
        const error = (field: keyof typeof wrong) => errorOf(field) ?? (checked ? wrong[field] : undefined);
        return (
          <>
            <SelectField label="Kind" options={options(NEWS)} value={draft.kind} onChange={(e) => set({ kind: e.target.value as AnnouncementIn["kind"] })} />
            <TextField label="Title" required maxLength={120} value={draft.title} error={error("title")} onChange={(e) => set({ title: e.target.value })} />
            <TextArea label="Message" hint="One or two sentences." rows={3} maxLength={500} value={draft.body} error={errorOf("body")} onChange={(e) => set({ body: e.target.value })} />
            <SelectField label="Who sees it" options={options(AUDIENCES)} value={draft.audience} onChange={(e) => set({ audience: e.target.value as AnnouncementIn["audience"] })} />
            <TextField label="Starts" hint="In your own time zone." type="datetime-local" required value={draft.starts} error={error("startsAt")} onChange={(e) => set({ starts: e.target.value })} />
            <TextField label="Ends" type="datetime-local" required value={draft.ends} error={error("endsAt")} onChange={(e) => set({ ends: e.target.value })} />
          </>
        );
      }}
    </FormDialog>
  );
}
