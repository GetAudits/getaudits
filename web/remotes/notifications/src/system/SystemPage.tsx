import { useCan } from "@getaudits/host-contract";
import { Button, Checkbox, DataTable, Dialog, EmptyState, ErrorPanel, FormErrors, PageHeader, useToast, type Column } from "@getaudits/ui-kit";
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
    { key: "name", header: "Notification", render: (s) => s.name },
    { key: "feature", header: "Feature", render: (s) => FEATURE_LABEL[s.feature] ?? s.feature },
    { key: "when", header: "When it is sent", render: (s) => s.when },
    { key: "channels", header: "Channels", render: (s) => channelText(s.channels) },
    { key: "status", header: "Status", render: (s) => (s.enabled ? "On" : "Off") },
    { key: "user", header: "People may turn off", render: (s) => (s.userControlled ? "Yes" : "No") },
  ];

  return (
    <>
      <PageHeader title="System notifications" />
      {error ? (
        <ErrorPanel title="Could not load system notifications" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />
      ) : (
        <DataTable
          caption="System notifications"
          columns={columns}
          rows={items ?? []}
          getRowId={(s) => s.key}
          page={1}
          size={Math.max(items?.length ?? 0, 1)}
          total={items?.length ?? 0}
          onChange={() => undefined}
          loading={items === null}
          emptyState={<EmptyState title="No system notifications" />}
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
