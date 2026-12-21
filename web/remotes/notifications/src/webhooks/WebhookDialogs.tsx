import { Button, Checkbox, Dialog, FormErrors, TextField, useToast, type FormError } from "@getaudits/ui-kit";
import { useState } from "react";
import { useNotificationsClient } from "../api/client";
import { problemOf } from "../api/errors";
import { createWebhook, editWebhook, webhookProblems, type EventOut, type WebhookOut } from "./webhooksApi";

type Draft = { name: string; url: string; events: string[]; active: boolean };
type Problems = ReturnType<typeof webhookProblems>;

/** Add or change a webhook; a new one's secret is handed to `onSecret` to be shown once. */
export function WebhookDialog({
  webhook,
  events,
  onClose,
  onSaved,
  onSecret,
}: {
  webhook: WebhookOut | null;
  events: EventOut[];
  onClose: () => void;
  onSaved: () => void;
  onSecret: (name: string, secret: string) => void;
}) {
  const client = useNotificationsClient();
  const toast = useToast();
  const [d, setD] = useState<Draft>(
    webhook ? { name: webhook.name, url: webhook.url, events: [...webhook.events], active: webhook.status === "active" } : { name: "", url: "", events: [], active: true },
  );
  const [problems, setProblems] = useState<Problems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function toggle(kind: string, on: boolean) {
    setD({ ...d, events: on ? [...d.events, kind] : d.events.filter((e) => e !== kind) });
  }

  async function save() {
    const found = webhookProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    const body = { name: d.name.trim(), url: d.url.trim(), events: d.events, active: d.active };
    try {
      if (webhook) {
        await editWebhook(client, webhook.id, body);
        toast.show({ tone: "success", message: `${body.name} saved` });
      } else {
        const made = await createWebhook(client, body);
        onSecret(made.webhook.name, made.secret);
      }
      onSaved();
    } catch (err) {
      const problem = problemOf(err);
      const field = (problem.details as { field?: string } | null | undefined)?.field;
      if (field === "url" || field === "name") setProblems({ [field]: problem.message });
      else setTopError(problem.message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = [
    problems.name ? { message: problems.name, field: "webhook-name" } : null,
    problems.url ? { message: problems.url, field: "webhook-url" } : null,
    problems.events ? { message: problems.events } : null,
  ].filter((e): e is FormError => e !== null);

  return (
    <Dialog
      open
      size="lg"
      title={webhook ? `Change ${webhook.name}` : "Add webhook"}
      onClose={onClose}
      dismissDisabled={saving}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={() => void save()} disabled={saving}>
            {saving ? "Saving" : webhook ? "Save" : "Add webhook"}
          </Button>
        </>
      }
    >
      {errors.length || topError ? <FormErrors title={errors.length ? "Please check these fields" : "Could not save"} errors={topError ? [{ message: topError }, ...errors] : errors} /> : null}
      <TextField id="webhook-name" label="Name" required maxLength={100} value={d.name} error={problems.name} onChange={(e) => setD({ ...d, name: e.target.value })} />
      <TextField
        id="webhook-url"
        label="Address"
        type="url"
        required
        maxLength={2000}
        value={d.url}
        error={problems.url}
        hint="An https address on the internet. Local and private network addresses are refused."
        onChange={(e) => setD({ ...d, url: e.target.value })}
      />
      <fieldset className="ga-webhook-events" aria-describedby={problems.events ? "webhook-events-error" : undefined}>
        <legend>Events to send</legend>
        {events.map((e) => (
          <Checkbox key={e.kind} label={e.label} hint={e.kind} checked={d.events.includes(e.kind)} onChange={(x) => toggle(e.kind, x.target.checked)} />
        ))}
        {problems.events ? (
          <p id="webhook-events-error" className="ga-field__error">
            {problems.events}
          </p>
        ) : null}
      </fieldset>
      <Checkbox
        label="Active"
        hint={webhook?.pausedReason === "failures" ? "Paused after 20 failed tries in a row. Turn it on to try again." : "Turn off to pause: no events are sent while it is paused."}
        checked={d.active}
        onChange={(e) => setD({ ...d, active: e.target.checked })}
      />
    </Dialog>
  );
}

/** Shows a secret once, after a webhook is added or its secret rotated. */
export function SecretDialog({ name, secret, onClose }: { name: string; secret: string; onClose: () => void }) {
  const [copy, setCopy] = useState<"idle" | "copied" | "failed">("idle");
  async function copySecret() {
    try {
      await navigator.clipboard.writeText(secret);
      setCopy("copied");
    } catch {
      setCopy("failed");
    }
  }
  return (
    <Dialog
      open
      title={`Secret for ${name}`}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={() => void copySecret()}>
            Copy secret
          </Button>
          <Button onClick={onClose}>Done</Button>
        </>
      }
    >
      <p>Store this secret now: it is not shown again. Use it to check the X-GetAudits-Signature header of each delivery.</p>
      <TextField label="Secret" readOnly value={secret} onFocus={(e) => e.target.select()} />
      <p role="status" className="ga-field__hint">
        {copy === "copied" ? "Secret copied." : copy === "failed" ? "Could not copy. Select the secret above and copy it yourself." : ""}
      </p>
      <p className="ga-field__hint">The signature is HMAC SHA-256 of the X-GetAudits-Timestamp value, a full stop and the request body, written as v1= and the hex digest.</p>
    </Dialog>
  );
}
