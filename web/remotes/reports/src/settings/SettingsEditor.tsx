import {
  Button,
  Checkbox,
  ConfirmDialog,
  ErrorPanel,
  SettingsSection,
  Spinner,
  TextArea,
  TextField,
  useToast,
} from "@getaudits/ui-kit";
import { moveItem, ReorderList } from "@getaudits/ui-parts/reorder";
import { useEffect, useRef, useState, type ChangeEvent } from "react";
import { useReportsClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import type { LogoOut, ReportModel, SettingsOut } from "../api/generated/reports/types.gen";
import { ReportView } from "../report/ReportView";
import { useLogoLinks } from "../shared/useLogoLinks";
import { LogoField } from "./LogoField";
import { archiveLogo, getSettings, listLogos, LOGO_MAX, LOGO_TYPES, preview, removeChecklistSettings, saveSettings, uploadLogo } from "./settingsApi";
import { draftOf, inputOf, PART_LABEL, problemsOf, TEXT_MAX, TITLE_MAX, type Draft } from "./settingsModel";

type Props = {
  /** A checklist's own settings, or null for the tenant's. */
  checklistId: string | null;
  checklistName?: string;
  canEdit: boolean;
  canArchive: boolean;
  onChanged: () => void;
};

/** Report settings for the tenant or one checklist, with a preview on a sample audit (FR-006-27). */
export function SettingsEditor({ checklistId, checklistName, canEdit, canArchive, onChanged }: Props) {
  const client = useReportsClient();
  const toast = useToast();
  const [loaded, setLoaded] = useState<SettingsOut | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [logos, setLogos] = useState<LogoOut[]>([]);
  const [error, setError] = useState<ApiProblem | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [previewing, setPreviewing] = useState(false);
  const [sample, setSample] = useState<ReportModel | null>(null);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const [uploading, setUploading] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const logoSrc = useLogoLinks(sample);

  useEffect(() => {
    const controller = new AbortController();
    setError(null);
    setLoaded(null);
    setSample(null);
    Promise.all([getSettings(client, checklistId, controller.signal), listLogos(client, controller.signal)]).then(
      ([s, l]) => {
        setLoaded(s);
        setDraft(draftOf(s.settings));
        setLogos(l);
        setErrors({});
      },
      (err: unknown) => {
        if (!isAbort(err)) setError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, checklistId, attempt]);

  if (error) {
    return <ErrorPanel title="Report settings could not be loaded" message={error.message} code={error.code} onRetry={() => setAttempt((n) => n + 1)} />;
  }
  if (!loaded || !draft) return <Spinner label="Loading report settings" />;

  const readOnly = !canEdit;
  const update = (patch: Partial<Draft>) => setDraft({ ...draft, ...patch });
  const scopeName = checklistId ? `${checklistName ?? "This checklist"}` : "All checklists";

  async function save() {
    const found = problemsOf(draft!);
    setErrors(found);
    if (Object.keys(found).length) return;
    setSaving(true);
    try {
      const saved = await saveSettings(client, checklistId, inputOf(draft!));
      setLoaded(saved);
      setDraft(draftOf(saved.settings));
      toast.show({ tone: "success", message: "Report settings saved. Current reports are being made again." });
      onChanged();
    } catch (err) {
      const p = problemOf(err);
      if (p.code === "unknown_logo") setErrors({ logos: "Choose a stored logo." });
      else setErrors(p.fieldErrors);
      toast.show({ tone: "error", message: p.message });
    } finally {
      setSaving(false);
    }
  }

  async function showPreview() {
    const found = problemsOf(draft!);
    setErrors(found);
    if (Object.keys(found).length) return;
    setPreviewing(true);
    try {
      setSample(await preview(client, inputOf(draft!)));
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    } finally {
      setPreviewing(false);
    }
  }

  async function remove() {
    if (!checklistId) return;
    try {
      await removeChecklistSettings(client, checklistId);
      toast.show({ tone: "success", message: `${scopeName} now uses the settings for all checklists.` });
      setConfirmRemove(false);
      setAttempt((n) => n + 1);
      onChanged();
    } catch (err) {
      toast.show({ tone: "error", message: problemOf(err).message });
    }
  }

  async function upload(e: ChangeEvent<HTMLInputElement>) {
    const file = e.currentTarget.files?.[0];
    e.currentTarget.value = "";
    if (!file) return;
    if (!(LOGO_TYPES as readonly string[]).includes(file.type)) {
      toast.show({ tone: "error", message: "Choose a PNG or JPEG image." });
      return;
    }
    if (file.size > LOGO_MAX) {
      toast.show({ tone: "error", message: "Choose an image of at most 1 MB." });
      return;
    }
    setUploading(true);
    try {
      const logo = await uploadLogo(client, file);
      setLogos((prev) => [logo, ...prev]);
      toast.show({ tone: "success", message: `${logo.fileName} added.` });
    } catch (err) {
      const p = problemOf(err);
      toast.show({ tone: "error", message: p.code === "unsupported_file" ? "That file is not the image type it claims to be." : p.message });
    } finally {
      setUploading(false);
    }
  }

  async function archive(logo: LogoOut) {
    try {
      await archiveLogo(client, logo.id);
      setLogos((prev) => prev.filter((l) => l.id !== logo.id));
      toast.show({ tone: "success", message: `${logo.fileName} archived.` });
    } catch (err) {
      const p = problemOf(err);
      toast.show({ tone: "error", message: p.code === "logo_in_use" ? "Report settings still use this logo." : p.message });
    }
  }

  const status = loaded.inherited
    ? "This checklist uses the settings for all checklists until you save its own."
    : loaded.isDefault
      ? "Default settings: nothing saved yet."
      : `Version ${loaded.version}.`;

  return (
    <div className="ga-reports-settings">
      <form
        className="ga-reports-settings__form"
        aria-label={`Report settings: ${scopeName}`}
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <SettingsSection title="Cover" help="The words at the top of the first page.">
        <TextField
          id="ga-report-title"
          label="Title"
          value={draft.title}
          maxLength={TITLE_MAX}
          required
          readOnly={readOnly}
          error={errors.title}
          onChange={(e) => update({ title: e.currentTarget.value })}
        />
        <Checkbox
          label="Show a description under the title"
          checked={draft.description.enabled}
          disabled={readOnly}
          onChange={(e) => update({ description: { ...draft.description, enabled: e.currentTarget.checked } })}
        />
        <TextArea
          id="ga-report-description"
          label="Description"
          value={draft.description.text}
          maxLength={TEXT_MAX}
          readOnly={readOnly}
          error={errors.description}
          onChange={(e) => update({ description: { ...draft.description, text: e.currentTarget.value } })}
        />
        </SettingsSection>
        <SettingsSection title="Confidentiality" help="Shown at the foot of every page.">
        <Checkbox
          label="Show the confidentiality text"
          checked={draft.confidentiality.enabled}
          disabled={readOnly}
          onChange={(e) => update({ confidentiality: { ...draft.confidentiality, enabled: e.currentTarget.checked } })}
        />
        <TextArea
          id="ga-report-confidentiality"
          label="Confidentiality text"
          value={draft.confidentiality.text}
          maxLength={TEXT_MAX}
          readOnly={readOnly}
          error={errors.confidentiality}
          onChange={(e) => update({ confidentiality: { ...draft.confidentiality, text: e.currentTarget.value } })}
        />
        </SettingsSection>
        <SettingsSection title="Parts, in order" help="Untick a part to leave it out. Move the parts to change their order.">
          {errors.parts ? <p className="ga-field__error" role="alert">{errors.parts}</p> : null}
          <ReorderList
            label="Report parts"
            items={draft.parts}
            getKey={(p) => p.key}
            getLabel={(p) => PART_LABEL[p.key]}
            disabled={readOnly}
            onMove={(from, to) => update({ parts: moveItem(draft.parts, from, to) })}
            renderItem={(p, i) => (
              <Checkbox
                label={`Show ${PART_LABEL[p.key]}`}
                checked={p.shown}
                disabled={readOnly}
                onChange={(e) => {
                  const shown = e.currentTarget.checked;
                  update({ parts: draft.parts.map((x, j) => (j === i ? { ...x, shown } : x)) });
                }}
              />
            )}
          />
        </SettingsSection>
        <SettingsSection title="Logos" help="PNG or JPEG, at most 1 MB each.">
        <div className="ga-reports-settings__logos">
          {errors.logos ? <p className="ga-field__error" role="alert">{errors.logos}</p> : null}
          <LogoField label="Primary logo" logos={logos} value={draft.primary} disabled={readOnly} onChange={(primary) => update({ primary })} />
          <LogoField label="Secondary logo" logos={logos} value={draft.secondary} disabled={readOnly} onChange={(secondary) => update({ secondary })} />
        </div>
        {canEdit ? (
          <div className="ga-reports-settings__upload">
            <label htmlFor="ga-report-logo-file" className="ga-label">
              Add a logo (PNG or JPEG, at most 1 MB)
            </label>
            <input id="ga-report-logo-file" ref={fileRef} type="file" accept={LOGO_TYPES.join(",")} disabled={uploading} onChange={upload} />
            {uploading ? <Spinner label="Uploading the logo" /> : null}
            {canArchive && logos.length ? (
              <ul className="ga-reports-settings__logo-list" aria-label="Stored logos">
                {logos.map((l) => (
                  <li key={l.id}>
                    {l.fileName}{" "}
                    <Button size="sm" variant="ghost" onClick={() => void archive(l)} aria-label={`Archive ${l.fileName}`}>
                      Archive
                    </Button>
                  </li>
                ))}
              </ul>
            ) : null}
          </div>
        ) : null}
        </SettingsSection>
        <div className="ga-save-bar">
          {canEdit ? (
            <Button type="submit" variant="primary" loading={saving}>
              Save settings
            </Button>
          ) : null}
          {canEdit ? (
            <Button onClick={() => void showPreview()} loading={previewing}>
              Preview
            </Button>
          ) : null}
          {checklistId && canArchive && !loaded.inherited ? (
            <Button variant="danger" onClick={() => setConfirmRemove(true)}>
              Use the settings for all checklists
            </Button>
          ) : null}
          <p>{status}</p>
        </div>
      </form>
      {sample ? (
        <section className="ga-reports-settings__preview" aria-labelledby="ga-report-preview">
          <h2 id="ga-report-preview">Preview on a sample audit</h2>
          <ReportView model={sample} logoSrc={logoSrc} />
        </section>
      ) : null}
      <ConfirmDialog
        open={confirmRemove}
        title={`Remove the settings of ${scopeName}?`}
        message="Its reports will use the settings for all checklists. Current reports are made again."
        confirmLabel="Remove"
        tone="danger"
        onConfirm={() => void remove()}
        onCancel={() => setConfirmRemove(false)}
      />
    </div>
  );
}
