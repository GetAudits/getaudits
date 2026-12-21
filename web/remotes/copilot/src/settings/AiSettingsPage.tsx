import { useCan } from "@getaudits/host-contract";
import { Button, Checkbox, ConfirmDialog, DateTimeText, Dialog, ErrorPanel, PageHeader, Spinner, useToast } from "@getaudits/ui-kit";
import { useEffect, useState } from "react";
import { useCopilotClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import { getAiSettingsApiCopilotAiSettingsGet, putAiSettingsApiCopilotAiSettingsPut } from "../api/generated/copilot/sdk.gen";
import type { AiSettingsOut } from "../api/generated/copilot/types.gen";
import { AI_SETTINGS } from "../features";

const number = new Intl.NumberFormat("en-GB");
// Tenant-wide times (no location): shown in the viewer's own zone.
const ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";

/**
 * AI settings (FR-010-01, 04): one switch, off by default. Turning it on shows the notice, which
 * the administrator accepts; a changed notice turns AI off until it is accepted again. The page
 * also shows this month's model tokens, used and remaining, and when the allowance resets.
 */
export function AiSettingsPage({ copilotPath }: { copilotPath: string }) {
  const client = useCopilotClient();
  const toast = useToast();
  const canEdit = useCan(AI_SETTINGS.edit);
  const [settings, setSettings] = useState<AiSettingsOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [asking, setAsking] = useState<"on" | "off" | null>(null);
  const [accepted, setAccepted] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [turnedOn, setTurnedOn] = useState(false);

  useEffect(() => {
    const ctrl = new AbortController();
    setError(null);
    unwrap(getAiSettingsApiCopilotAiSettingsGet({ client, signal: ctrl.signal })).then(setSettings, (err) => {
      if (!isAbort(err)) setError(problemOf(err).message);
    });
    return () => ctrl.abort();
  }, [client, attempt]);

  async function save(enabled: boolean) {
    if (!settings) return;
    setSaving(true);
    setSaveError(null);
    try {
      const next = await unwrap(
        putAiSettingsApiCopilotAiSettingsPut({
          client,
          body: { enabled, noticeVersion: enabled ? settings.noticeVersion : null },
        }),
      );
      setSettings(next);
      setAsking(null);
      setAccepted(false);
      setTurnedOn(enabled);
      toast.show({ message: enabled ? "AI features are on" : "AI features are off", tone: "success" });
    } catch (err) {
      setSaveError(problemOf(err).message);
    } finally {
      setSaving(false);
    }
  }

  if (error) return <ErrorPanel title="Could not load the AI settings" message={error} onRetry={() => setAttempt((a) => a + 1)} />;
  if (!settings) return <Spinner label="Loading the AI settings" />;

  const { usage } = settings;
  const changedNotice = !settings.enabled && settings.acceptedVersion && settings.acceptedVersion !== settings.noticeVersion;
  return (
    <div className="ga-copilot-settings">
      <PageHeader
        title="AI settings"
        description="Copilot, Create with AI, Convert document and AI insights use Amazon Bedrock. AI features are off until an administrator turns them on."
      />
      <section aria-labelledby="ga-ai-switch">
        <h2 id="ga-ai-switch">AI features</h2>
        <p>
          <strong>{settings.enabled ? "On" : "Off"}</strong>
          {settings.enabled && settings.acceptedAt ? (
            <>
              {" "}
              since the notice was accepted on <DateTimeText value={settings.acceptedAt} timeZone={ZONE} />.
            </>
          ) : null}
        </p>
        {changedNotice ? (
          <p role="status">The notice has changed. AI features stay off until an administrator accepts the new notice.</p>
        ) : null}
        {turnedOn ? (
          <p role="status">
            The menu shows Copilot the next time the page loads. <a href={copilotPath}>Open Copilot</a>
          </p>
        ) : null}
        {canEdit ? (
          settings.enabled ? (
            <Button variant="danger" onClick={() => setAsking("off")}>
              Turn off AI features
            </Button>
          ) : (
            <Button variant="primary" onClick={() => setAsking("on")}>
              Turn on AI features
            </Button>
          )
        ) : (
          <p className="ga-copilot-muted">Only administrators with AI settings access can change this.</p>
        )}
      </section>

      <section aria-labelledby="ga-ai-usage">
        <h2 id="ga-ai-usage">This month's usage</h2>
        <dl className="ga-copilot-usage">
          <dt>Used</dt>
          <dd>{number.format(usage.used)} tokens</dd>
          <dt>Remaining</dt>
          <dd>{number.format(usage.remaining)} tokens</dd>
          <dt>Monthly allowance</dt>
          <dd>{number.format(usage.allowance)} tokens</dd>
          <dt>Resets</dt>
          <dd>
            <DateTimeText value={usage.resetsAt} timeZone={ZONE} />
          </dd>
        </dl>
        <p className="ga-copilot-muted">
          At 80 percent the administrator who turned AI on gets one email. When the allowance is used, AI features pause until it resets.
        </p>
      </section>

      <section aria-labelledby="ga-ai-notice">
        <h2 id="ga-ai-notice">Notice</h2>
        <p className="ga-copilot-muted">
          Provider: {settings.provider}. Processing region: {settings.region}.
        </p>
        {settings.notice.map((p, i) => (
          <p key={i}>{p}</p>
        ))}
      </section>

      <Dialog
        open={asking === "on"}
        title="Turn on AI features"
        description="Read the notice before you turn AI features on."
        onClose={() => setAsking(null)}
        dismissDisabled={saving}
        size="lg"
        footer={
          <>
            <Button variant="secondary" onClick={() => setAsking(null)} disabled={saving}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => void save(true)} disabled={!accepted} loading={saving}>
              Turn on
            </Button>
          </>
        }
      >
        {settings.notice.map((p, i) => (
          <p key={i}>{p}</p>
        ))}
        <Checkbox label="I have read the notice and accept it for our organisation" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
        {saveError ? <p role="alert">{saveError}</p> : null}
      </Dialog>

      <ConfirmDialog
        open={asking === "off"}
        title="Turn off AI features?"
        message="Copilot, Create with AI, Convert document and AI insights stop at once for everyone. Nothing already saved changes."
        confirmLabel="Turn off"
        tone="danger"
        busy={saving}
        onConfirm={() => void save(false)}
        onCancel={() => setAsking(null)}
      />
    </div>
  );
}
