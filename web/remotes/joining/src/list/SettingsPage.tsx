import { Button, Checkbox, ErrorPanel, PageHeader, SelectField, SettingsSection, TagField, TextArea, useToast } from "@getaudits/ui-kit";
import { useState, type FormEvent } from "react";
import { useJoiningClient } from "../api/client";
import { problemOf, unwrap, type ApiProblem } from "../api/errors";
import { readSettingsApiJoiningSettingsGet, saveSettingsApiJoiningSettingsPut } from "../api/generated/joining/sdk.gen";
import type { SettingsIo } from "../api/generated/joining/types.gen";
import { Loaded } from "../shared/Loaded";
import { useResource } from "../shared/useResource";

const DAYS = ([3, 7, 14, 30] as const).map((d) => ({ value: String(d), label: `${d} days` }));
const DOMAIN = /^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/;

/** How invitations work in this organisation (FR-033-09). */
export function SettingsPage() {
  const client = useJoiningClient();
  const settings = useResource((signal) => unwrap(readSettingsApiJoiningSettingsGet({ client, signal })), "settings");
  return (
    <>
      <PageHeader title="Invitation settings" description="They apply to invitations sent from now on." />
      <Loaded from={settings} what="invitation settings">
        {(saved) => <SettingsForm saved={saved} onSave={(body) => unwrap(saveSettingsApiJoiningSettingsPut({ client, body }))} />}
      </Loaded>
    </>
  );
}

function SettingsForm({ saved, onSave }: { saved: SettingsIo; onSave: (body: SettingsIo) => Promise<SettingsIo> }) {
  const toast = useToast();
  const [draft, setDraft] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<ApiProblem | null>(null);
  const set = (patch: Partial<SettingsIo>) => setDraft((d) => ({ ...d, ...patch }));
  const domains = draft.domains ?? [];
  const wrong = domains.find((d) => !DOMAIN.test(d));

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (wrong) return;
    setBusy(true);
    setProblem(null);
    try {
      setDraft(await onSave(draft));
      toast.show({ message: "Settings saved", tone: "success" });
    } catch (err) {
      setProblem(problemOf(err));
    }
    setBusy(false);
  }

  return (
    <form onSubmit={(e) => void submit(e)} noValidate aria-label="Invitation settings">
      {problem ? <ErrorPanel title="The settings were not saved" message={problem.message} /> : null}
      <SettingsSection title="The link" help="A link works once, and only for the person it was sent to." disabled={busy}>
        <SelectField label="An invitation works for" options={DAYS} value={String(draft.days ?? 7)} onChange={(e) => set({ days: Number(e.target.value) as SettingsIo["days"] })} />
        <Checkbox label="Remind people once, two days before it ends" checked={draft.remind ?? true} onChange={(e) => set({ remind: e.target.checked })} />
      </SettingsSection>
      <SettingsSection title="Who may be invited" help="Leave this empty to allow any address." disabled={busy}>
        <TagField
          label="Email domains"
          hint="Such as example.com. Press Enter after each one."
          value={domains}
          maxTags={50}
          disabled={busy}
          error={wrong ? `"${wrong}" is not a domain. Use one such as example.com.` : undefined}
          onChange={(tags) => set({ domains: tags.map((t) => t.toLowerCase().replace(/^@/, "")) })}
        />
      </SettingsSection>
      <SettingsSection title="The usual message" help="It is filled in for you on each invitation, and can be changed there." disabled={busy}>
        <TextArea label="Message" hint="No web addresses." rows={3} maxLength={500} value={draft.message ?? ""} onChange={(e) => set({ message: e.target.value })} />
      </SettingsSection>
      <Button type="submit" variant="primary" loading={busy}>
        Save settings
      </Button>
    </form>
  );
}
