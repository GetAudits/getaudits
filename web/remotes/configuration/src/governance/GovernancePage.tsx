import { useCan } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  ConfirmDialog,
  DateTimeText,
  ErrorPanel,
  FormErrors,
  PageHeader,
  SelectField,
  SettingsSection,
  Spinner,
  formatDate,
  useToast,
} from "@getaudits/ui-kit";
import { useEffect, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { ACTIONS } from "../features";
import { VIEWER_ZONE } from "../users/ActivityDialog";
import {
  ACCURACY_OPTIONS,
  CAPTURE_OPTIONS,
  DATE_FORMAT_OPTIONS,
  getGovernance,
  resetGovernance,
  saveGovernance,
  type GovernanceIn,
  type GovernanceOut,
} from "./governanceApi";
import { SignInSettings } from "./SignInSettings";

// 009 T17 (FR-009-18, 20; AC-009-11): location capture, photo stamps, accuracy and the date format.
// 009 T30: sign-in methods and password expiry below, in their own form (SignInSettings).

const fieldsOf = (g: GovernanceOut): GovernanceIn => ({
  captureAtStart: g.captureAtStart,
  captureAtCompletion: g.captureAtCompletion,
  stampPhotos: g.stampPhotos,
  galleryPhotoDetails: g.galleryPhotoDetails,
  accuracy: g.accuracy,
  dateFormat: g.dateFormat,
});

export function GovernancePage() {
  const client = usePlatformClient();
  const canEdit = useCan(ACTIONS.governance.edit);
  const toast = useToast();
  const [saved, setSaved] = useState<GovernanceOut | null>(null);
  const [draft, setDraft] = useState<GovernanceIn | null>(null);
  const [loadError, setLoadError] = useState<ApiProblem | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmReset, setConfirmReset] = useState(false);
  const [reload, setReload] = useState(0);

  useEffect(() => {
    const abort = new AbortController();
    setLoadError(null);
    getGovernance(client, abort.signal).then(
      (g) => {
        setSaved(g);
        setDraft(fieldsOf(g));
      },
      (err) => {
        if (!isAbort(err)) setLoadError(problemOf(err));
      },
    );
    return () => abort.abort();
  }, [client, reload]);

  const header = (
    <PageHeader
      title="Governance"
      description="Rules that apply to everyone."
    />
  );
  if (loadError) {
    return (
      <>
        {header}
        <ErrorPanel
          title="Governance settings could not be loaded"
          message={loadError.message}
          code={loadError.code}
          onRetry={() => setReload((n) => n + 1)}
        />
      </>
    );
  }
  if (!saved || !draft) return <Spinner label="Loading governance settings" />;

  const set = (patch: Partial<GovernanceIn>) => setDraft((d) => (d ? { ...d, ...patch } : d));
  const changed = JSON.stringify(draft) !== JSON.stringify(fieldsOf(saved));
  const run = async (call: () => Promise<GovernanceOut>, message: string) => {
    setBusy(true);
    setSaveError(null);
    try {
      const out = await call();
      setSaved(out);
      setDraft(fieldsOf(out));
      toast.show({ message, tone: "success" });
    } catch (err) {
      setSaveError(problemOf(err).message);
    } finally {
      setBusy(false);
      setConfirmReset(false);
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    void run(
      () => saveGovernance(client, draft),
      "Governance settings saved. People see them the next time they sign in.",
    );
  };

  return (
    <>
      {header}
      <form onSubmit={submit} aria-label="Governance settings">
        <FormErrors errors={saveError ? [{ message: saveError }] : []} />
        <SettingsSection title="Location" help="Where an audit was done. A person can still refuse on their device." disabled={!canEdit || busy}>
          <SelectField
            label="Capture location when an audit starts"
            hint="Required means an audit cannot start without the device's location."
            value={draft.captureAtStart}
            options={CAPTURE_OPTIONS}
            onChange={(e) =>
              set({ captureAtStart: e.target.value as GovernanceIn["captureAtStart"] })
            }
          />
          <SelectField
            label="Capture location when an audit is submitted"
            hint="Required means an audit cannot be submitted without the device's location."
            value={draft.captureAtCompletion}
            options={CAPTURE_OPTIONS}
            onChange={(e) =>
              set({ captureAtCompletion: e.target.value as GovernanceIn["captureAtCompletion"] })
            }
          />
          <SelectField
            label="Location accuracy"
            hint="How close the device's location must be when capture is required."
            value={draft.accuracy}
            options={ACCURACY_OPTIONS}
            onChange={(e) => set({ accuracy: e.target.value as GovernanceIn["accuracy"] })}
          />
        </SettingsSection>
        <SettingsSection title="Photos" help="What a photo carries with it." disabled={!canEdit || busy}>
          <Checkbox
            label="Stamp camera photos with the date, time and location"
            hint="The stamp is drawn into the photo; the photo as taken is kept with it."
            checked={draft.stampPhotos}
            onChange={(e) => set({ stampPhotos: e.target.checked })}
          />
          <Checkbox
            label="Show date, time and location of photos in the media gallery"
            checked={draft.galleryPhotoDetails}
            onChange={(e) => set({ galleryPhotoDetails: e.target.checked })}
          />
        </SettingsSection>
        <SettingsSection title="Dates" help="How every date is written." disabled={!canEdit || busy}>
          <SelectField
            label="Date format"
            hint={`Every date in GetAudits uses it, for example ${formatDate("2027-01-06", draft.dateFormat)}. Stored dates do not change.`}
            value={draft.dateFormat}
            options={DATE_FORMAT_OPTIONS}
            onChange={(e) => set({ dateFormat: e.target.value as GovernanceIn["dateFormat"] })}
          />
        </SettingsSection>
        {canEdit ? (
          <div className="ga-save-bar">
            <Button type="submit" loading={busy} disabled={!changed}>
              Save
            </Button>
            <Button
              type="button"
              variant="secondary"
              disabled={busy}
              onClick={() => setConfirmReset(true)}
            >
              Reset to defaults
            </Button>
            <p>
              {saved.updatedAt ? (
                <>
                  Last saved <DateTimeText value={saved.updatedAt} timeZone={VIEWER_ZONE} />.
                </>
              ) : (
                "These are the defaults; nothing has been saved yet."
              )}
            </p>
          </div>
        ) : (
          <p>Only people who can edit governance can change these settings.</p>
        )}
      </form>
      <SignInSettings saved={saved} onSaved={setSaved} />
      <ConfirmDialog
        open={confirmReset}
        title="Reset to defaults"
        message="Location capture goes off, photos are not stamped and dates show as 6 Jan 2027. Reset?"
        confirmLabel="Reset"
        busy={busy}
        onCancel={() => setConfirmReset(false)}
        onConfirm={() =>
          void run(() => resetGovernance(client), "Governance settings reset to the defaults.")
        }
      />
    </>
  );
}
