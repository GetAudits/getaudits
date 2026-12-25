import { useCan, useCompany, useHost } from "@getaudits/host-contract";
import { Button, EmptyState, ErrorPanel, formatDate, FormErrors, PageHeader, Spinner, useToast } from "@getaudits/ui-kit";
import { Stepper } from "@getaudits/ui-parts/stepper";
import { useAddInPlace } from "@getaudits/ui-parts/add";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useFormsClient, usePlatformClient, useSchedulesClient } from "../api/client";
import { ApiFailure } from "../api/errors";
import type { PreviewOut, ScheduleOut } from "../api/generated/schedules/types.gen";
import { ACTIONS } from "../features";
import { useDepartments } from "../shared/useDepartments";
import { getOccurrence, splitOccurrence, zoneDateTime } from "../occurrences/actionsApi";
import { getSchedule, loadLists, loadResponsible, previewSchedule, saveSchedule } from "./wizardApi";
import { ConfigurationStep, DetailsStep, RemindersStep } from "./steps";
import {
  emptyDraft,
  fromSchedule,
  resolvePicks,
  STEPS,
  stepErrors,
  toBody,
  windowEnd,
  type Draft,
  type Lists,
} from "./wizardModel";

export type WizardMode = "new" | "edit" | "clone" | "split";

const HEADINGS: Record<WizardMode, string> = {
  new: "New schedule",
  edit: "Edit schedule",
  clone: "Clone schedule",
  split: "Edit this and following events",
};
const NO_LISTS: Lists = { locations: [], people: [], checklists: [], locationTags: [], userTags: [] };

/** Today in the browser's time zone, as YYYY-MM-DD. */
function localToday(): string {
  return new Intl.DateTimeFormat("en-CA", { year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date());
}

/** A calendar date in the tenant's format (009 T17; FR-009-20). */
const dateText = (iso: string): string => formatDate(iso);

function message(err: unknown): string {
  return err instanceof ApiFailure ? err.problem.message : "Something went wrong. Try again.";
}

export type ScheduleWizardProps = {
  mode: WizardMode;
  /** Edit and clone: the schedule. */
  scheduleId?: string;
  /** Split: the occurrence the new schedule starts from (FR-004-14). */
  occurrenceId?: string;
  root: string;
};

/** The four-step schedule form (FR-004-01 to 08, 11). */
export function ScheduleWizard({ mode, scheduleId, occurrenceId, root }: ScheduleWizardProps) {
  const changing = mode === "edit" || mode === "split";
  const allowed = useCan(changing ? ACTIONS.edit : ACTIONS.create);
  const host = useHost();
  const company = useCompany();
  const schedules = useSchedulesClient();
  const platform = usePlatformClient();
  const forms = useFormsClient();
  const departments = useDepartments();
  const toast = useToast();
  const navigate = useNavigate();
  const heading = useRef<HTMLHeadingElement>(null);

  const [draft, setDraft] = useState<Draft | null>(() =>
    mode === "new" ? emptyDraft({ id: company.id, name: company.name }, localToday()) : null,
  );
  const [loadError, setLoadError] = useState<string | null>(null);
  const [archived, setArchived] = useState(false);
  const [lists, setLists] = useState<Lists>(NO_LISTS);
  const [listsState, setListsState] = useState<"loading" | "ready" | "error">("loading");
  const [listsTry, setListsTry] = useState(0);
  const listsFor = useRef("");
  const [responsible, setResponsible] = useState<Record<string, string[]>>({});
  const [step, setStep] = useState(0);
  const [shown, setShown] = useState<Record<string, string>>({});
  const [preview, setPreview] = useState<PreviewOut | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [previewTry, setPreviewTry] = useState(0);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);

  // Edit and clone start from the saved schedule.
  useEffect(() => {
    if (mode === "new" || !allowed) return;
    const abort = new AbortController();
    const load = async () => {
      if (mode === "split") {
        const occ = await getOccurrence(schedules, occurrenceId ?? "", abort.signal);
        const s = await getSchedule(schedules, occ.scheduleId, abort.signal);
        const start = zoneDateTime(occ.startsAt, occ.timeZone).date;
        setArchived(s.status === "archived");
        setDraft({ ...fromSchedule(s, "edit", localToday()), start });
        return;
      }
      const s: ScheduleOut = await getSchedule(schedules, scheduleId ?? "", abort.signal);
      setArchived(mode === "edit" && s.status === "archived");
      setDraft(fromSchedule(s, mode, localToday()));
    };
    load().catch((err: unknown) => {
      if (!abort.signal.aborted) setLoadError(message(err));
    });
    return () => abort.abort();
  }, [mode, scheduleId, occurrenceId, schedules, allowed]);

  const companyId = draft?.companyId;
  useEffect(() => {
    if (!companyId || !allowed) return;
    const abort = new AbortController();
    // Read again after an addition, the step stays on show with what was picked.
    if (listsFor.current !== companyId) setListsState("loading");
    loadLists({ platform, forms }, companyId, abort.signal).then(
      (out) => {
        listsFor.current = companyId;
        setLists(out);
        setListsState("ready");
      },
      () => {
        if (!abort.signal.aborted) setListsState("error");
      },
    );
    return () => abort.abort();
  }, [companyId, platform, forms, allowed, listsTry]);

  const base = useMemo(() => (draft ? resolvePicks(draft, lists) : {}), [draft, lists]);
  const locationKey = (base.locations ?? []).map((l) => l.id).join(",");
  const responsibleOnly = draft?.responsibleOnly ?? false;
  useEffect(() => {
    if (!responsibleOnly || !locationKey) return;
    const abort = new AbortController();
    loadResponsible(platform, locationKey.split(","), abort.signal).then(setResponsible, () => {
      if (!abort.signal.aborted) setResponsible({});
    });
    return () => abort.abort();
  }, [responsibleOnly, locationKey, platform]);

  const resolved = useMemo(
    () => (draft ? resolvePicks(draft, lists, responsibleOnly ? responsible : undefined) : {}),
    [draft, lists, responsible, responsibleOnly],
  );

  // The review step asks the service what the schedule would create (FR-004-08).
  useEffect(() => {
    if (step !== 3 || !draft) return;
    const abort = new AbortController();
    setPreview(null);
    setPreviewError(null);
    previewSchedule(schedules, toBody(draft, resolved), abort.signal).then(setPreview, (err: unknown) => {
      if (!abort.signal.aborted) setPreviewError(message(err));
    });
    return () => abort.abort();
    // The draft cannot change on the review step; the preview reruns when it is opened again.
  }, [step, previewTry, schedules]);

  useEffect(() => {
    heading.current?.focus();
  }, [step]);

  const set = useCallback((patch: Partial<Draft>) => setDraft((d) => (d ? { ...d, ...patch } : d)), []);

  const addLocation = useAddInPlace(host, {
    allowed: useCan("location:portal:create"),
    remote: "configuration",
    exposed: "AddLocation",
    label: "Add location",
    props: { companyId },
    onAdded: (item) => {
      setDraft((d) => (d ? { ...d, locationIds: [...d.locationIds, item.id] } : d));
      setListsTry((n) => n + 1);
    },
  });
  const mayMake = useCan("checklist:portal:create");
  const mayPublish = useCan("checklist:portal:edit");
  const addChecklist = useAddInPlace(host, {
    allowed: mayMake && mayPublish,
    remote: "forms",
    exposed: "AddChecklist",
    label: "Add checklist",
    onAdded: (item) => {
      setDraft((d) => (d ? { ...d, checklistIds: [...d.checklistIds, item.id] } : d));
      setListsTry((n) => n + 1);
    },
  });

  if (!allowed) {
    return (
      <EmptyState
        title={changing ? "You cannot edit schedules" : "You cannot create schedules"}
        description="Ask an administrator for access."
        action={<Link data-back to={root}>Back to schedules</Link>}
      />
    );
  }
  if (loadError) return <ErrorPanel title="Could not open the schedule" message={loadError} />;
  if (!draft) return <Spinner label="Loading schedule" />;
  if (archived) {
    return (
      <EmptyState
        title="This schedule is archived"
        description="Restore the schedule before editing it."
        action={<Link to={`${root}archived`}>Archived schedules</Link>}
      />
    );
  }

  const errors = stepErrors(step, draft, resolved);
  const go = (next: number) => {
    setShown({});
    setSaveError(null);
    setStep(next);
  };
  const onNext = () => {
    if (Object.keys(errors).length > 0) {
      setShown(errors);
      return;
    }
    go(step + 1);
  };
  const onSave = async () => {
    setSaving(true);
    setSaveError(null);
    try {
      const body = toBody(draft, resolved);
      if (mode === "split") await splitOccurrence(schedules, occurrenceId ?? "", body);
      else await saveSchedule(schedules, body, mode === "edit" ? scheduleId : undefined);
      toast.show({ message: "Schedule saved", tone: "success" });
      navigate(root);
    } catch (err) {
      setSaveError(message(err));
      setSaving(false);
    }
  };
  const visible = Object.keys(shown).length ? errors : {};
  const canSave = preview !== null && preview.total > 0 && !saving;

  return (
    <div className="ga-schedules-wizard">
      <PageHeader title={HEADINGS[mode]} description="Which audits happen, where, and when." />
      <Stepper steps={[...STEPS]} current={step} onSelect={(i) => go(i)} />
      <h2 ref={heading} tabIndex={-1}>
        {STEPS[step]}
      </h2>
      <FormErrors errors={Object.values(visible).map((m) => ({ message: m }))} />
      {step === 0 && listsState === "loading" ? <Spinner label="Loading locations, checklists and people" /> : null}
      {step === 0 && listsState === "error" ? (
        <ErrorPanel
          title="Could not load what you can pick"
          message="Locations, checklists or people did not load."
          onRetry={() => setListsTry((n) => n + 1)}
        />
      ) : null}
      {step === 0 && listsState === "ready" ? (
        <DetailsStep
          draft={draft}
          set={set}
          errors={visible}
          lists={lists}
          resolved={resolved}
          companies={host.companies}
          departmentName={departments.label}
          addLocation={addLocation.button}
          addChecklist={addChecklist.button}
        />
      ) : null}
      {step === 1 ? <ConfigurationStep draft={draft} set={set} errors={visible} /> : null}
      {step === 2 ? <RemindersStep draft={draft} set={set} errors={visible} /> : null}
      {step === 3 ? (
        <Review
          draft={draft}
          preview={preview}
          error={previewError}
          onRetry={() => setPreviewTry((n) => n + 1)}
        />
      ) : null}
      {saveError ? (
        <div role="alert" className="ga-field__error">
          {saveError}
        </div>
      ) : null}
      <div className="ga-save-bar">
        {step > 0 ? (
          <Button variant="secondary" onClick={() => go(step - 1)}>
            Back
          </Button>
        ) : null}
        {step < 3 ? (
          <Button onClick={onNext} disabled={step === 0 && listsState !== "ready"}>
            Next
          </Button>
        ) : (
          <Button onClick={onSave} disabled={!canSave} loading={saving}>
            Save schedule
          </Button>
        )}
        <Link className="ga-button ga-button--ghost" to={root}>
          Cancel
        </Link>
      </div>
      {addLocation.dialog}
      {addChecklist.dialog}
    </div>
  );
}

function Review({
  draft,
  preview,
  error,
  onRetry,
}: {
  draft: Draft;
  preview: PreviewOut | null;
  error: string | null;
  onRetry: () => void;
}) {
  if (error) return <ErrorPanel title="Could not work out the occurrences" message={error} onRetry={onRetry} />;
  if (!preview) return <Spinner label="Working out the occurrences" />;
  return (
    <>
      <dl className="ga-schedules-wizard__summary">
        <dt>Title</dt>
        <dd>{draft.titleEdited ? draft.title.trim() : preview.suggestedTitle}</dd>
        <dt>Company</dt>
        <dd>{draft.companyName}</dd>
        <dt>Window</dt>
        <dd>
          {draft.startTime} to {windowEnd(draft.startTime, draft.durationMinutes)}
        </dd>
      </dl>
      {preview.total === 0 ? (
        <p role="alert" className="ga-field__error">
          This schedule would create no occurrences in the next 90 days. Change the dates or the frequency.
        </p>
      ) : (
        <p>
          {preview.total} occurrences in the first 90 days, up to {dateText(preview.horizonUntil)}
        </p>
      )}
      <table className="ga-table">
        <caption>Occurrences per location and checklist</caption>
        <thead>
          <tr>
            <th scope="col">Location</th>
            <th scope="col">Checklist</th>
            <th scope="col">Occurrences</th>
          </tr>
        </thead>
        <tbody>
          {preview.counts.map((c) => (
            <tr key={`${c.locationId}-${c.checklistId}`}>
              <td>{c.locationName}</td>
              <td>{c.checklistName}</td>
              <td>{c.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
