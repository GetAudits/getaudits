import { useCan } from "@getaudits/host-contract";
import { Button, Checkbox, DataTable, Dialog, EmptyState, ErrorPanel, FilterBar, FormErrors, PageHeader, SearchBox, Status, Switch, useToast, type Column } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap, type ApiProblem } from "../api/errors";
import { listSystemApiNotificationsSystemNotificationsGet, setSystemApiNotificationsSystemNotificationsKeyPut } from "../api/generated/notifications/sdk.gen";
import type { SystemOut } from "../api/generated/notifications/types.gen";
import { SETTINGS } from "../features";
import { ChannelChoice, channelText, FEATURE_LABEL, type Channel } from "../shared/labels";

function SystemDialog({ item, onClose, onSaved }: { item: SystemOut; onClose: () => void; onSaved: (s: SystemOut) => void }) {
  const client = useNotificationsClient();
  const toast = useToast();
  const [enabled, setEnabled] = useState(item.enabled);
  const [userControlled, setUserControlled] = useState(item.userControlled);
  const [channels, setChannels] = useState<Channel[]>(item.channels as Channel[]);
  const [problem, setProblem] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  async function save() {
    if (enabled && channels.length === 0) return setProblem("Choose at least one channel, or switch the notification off.");
    setProblem(null);
    setSaving(true);
    try {
      const saved = await unwrap(setSystemApiNotificationsSystemNotificationsKeyPut({ client, path: { key: item.key }, body: { enabled, userControlled, channels } }));
      toast.show({ tone: "success", message: `${item.name} saved` });
      onSaved(saved);
    } catch (err) {
      setProblem(problemOf(err).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title={`Change ${item.name}`}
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
      <FormErrors errors={problem ? [{ message: problem }] : []} />
      <p>{item.when}</p>
      <Checkbox label="On" checked={enabled} onChange={(e) => setEnabled(e.target.checked)} />
      <ChannelChoice value={channels} onChange={setChannels} />
      <Checkbox label="People may turn this off for themselves" checked={userControlled} onChange={(e) => setUserControlled(e.target.checked)} />
    </Dialog>
  );
}

/** System notifications: on or off, channels, and whether people may turn each off (FR-006-34). */
export function SystemPage() {
  const client = useNotificationsClient();
  const canEdit = useCan(SETTINGS.edit);
  const [items, setItems] = useState<SystemOut[] | null>(null);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [editing, setEditing] = useState<SystemOut | null>(null);
  const [feature, setFeature] = useState("");
  const [text, setText] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    unwrap(listSystemApiNotificationsSystemNotificationsGet({ client, signal: controller.signal })).then(
      (res) => setItems(res.items),
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, attempt]);

  const columns: Column<SystemOut>[] = [
    { key: "name", header: "Notification", render: (s) => (
        <>
          {s.name}
          <span className="ga-sub">{FEATURE_LABEL[s.feature] ?? s.feature}</span>
        </>
      ) },
    { key: "when", header: "Sent when", render: (s) => s.when },
    { key: "channels", header: "Channels", render: (s) => channelText(s.channels) },
    { key: "user", header: "People can turn it off", render: (s) => (s.userControlled ? "Yes" : "No") },
    { key: "status", header: "Status", render: (s) => <Status tone={s.enabled ? "ok" : "quiet"}>{s.enabled ? "On" : "Off"}</Status> },
  ];
  const features = [...new Set((items ?? []).map((s) => s.feature))];
  const wanted = text.trim().toLowerCase();
  const shown = (items ?? []).filter((s) => (!feature || s.feature === feature) && `${s.name} ${s.when}`.toLowerCase().includes(wanted));

  return (
    <>
      <PageHeader title="System notifications" description="Sent by GetAudits when something happens. Turn each on or off, and choose how it is sent." />
      {error ? (
        <ErrorPanel title="Could not load system notifications" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : (
        <DataTable
          caption="System notifications"
          columns={columns}
          rows={shown}
          getRowId={(s) => s.key}
          page={1}
          size={Math.max(shown.length, 1)}
          total={shown.length}
          onChange={() => undefined}
          loading={items === null}
          emptyState={<EmptyState title={items?.length ? "No notifications match" : "No system notifications"} />}
          filters={
            <FilterBar
              resultCount={items ? shown.length : undefined}
              resultLabel={(n) => `${n} ${n === 1 ? "notification" : "notifications"}`}
              search={<SearchBox label="Search notifications" onSearch={setText} />}
            >
              <Switch
                label="Feature"
                options={[{ value: "", label: "All" }, ...features.map((f) => ({ value: f as string, label: FEATURE_LABEL[f] ?? f }))]}
                value={feature}
                onChange={setFeature}
              />
            </FilterBar>
          }
          rowActions={(s) =>
            canEdit ? (
              <Button size="sm" variant="secondary" aria-label={`Change ${s.name}`} onClick={() => setEditing(s)}>
                Change
              </Button>
            ) : null
          }
        />
      )}
      {editing ? (
        <SystemDialog
          item={editing}
          onClose={() => setEditing(null)}
          onSaved={(saved) => {
            setItems((list) => (list ? list.map((i) => (i.key === saved.key ? saved : i)) : list));
            setEditing(null);
          }}
        />
      ) : null}
    </>
  );
}
