import { useHost } from "@getaudits/host-contract";
import type { AddedItem } from "@getaudits/ui-parts/add";
import { AddHere } from "@getaudits/ui-parts/add-here";
import { useGrowingPicks } from "../shared/useGrowingPicks";
import { Button, Checkbox, Dialog, ErrorPanel, FormErrors, SelectField, Spinner, Status, TextField, useToast, type Column, type FormError } from "@getaudits/ui-kit";
import { useCallback, useEffect, useState } from "react";
import { useFormsClient, useNotificationsClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import {
  archiveCustomApiNotificationsCustomNotificationsCustomIdArchivePost,
  createCustomApiNotificationsCustomNotificationsPost,
  editCustomApiNotificationsCustomNotificationsCustomIdPut,
  listCustomApiNotificationsCustomNotificationsGet,
  restoreCustomApiNotificationsCustomNotificationsCustomIdRestorePost,
} from "../api/generated/notifications/sdk.gen";
import type { CustomOut } from "../api/generated/notifications/types.gen";
import { SETTINGS } from "../features";
import { ArchivableList } from "../shared/ArchivableList";
import { ChannelChoice, channelText, FEATURE_LABEL } from "../shared/labels";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { asOptions, loadQuestions, usePicks, type Picks, type QuestionPick } from "../shared/picks";
import { describeRecipients, RecipientsField } from "../shared/RecipientsField";
import { customProblems, fromCustom, newCustom, toCustomIn, TRIGGERS, triggerText, type CustomDraft, type CustomProblems, type Feature } from "./customModel";

const SERVER_FIELD: Record<string, keyof CustomProblems> = {
  missing_value: "value",
  missing_questions: "questions",
  missing_days: "days",
  no_recipients: "recipients",
  emails_not_allowed: "recipients",
};

function QuestionPicker({ picks, onChecklistAdded, value, onChange, error }: { picks: Picks; onChecklistAdded: (item: AddedItem) => void; value: string[]; onChange: (ids: string[]) => void; error?: string }) {
  const forms = useFormsClient();
  const host = useHost();
  const [checklistId, setChecklistId] = useState("");
  const [questions, setQuestions] = useState<QuestionPick[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const checklist = picks.checklists?.find((c) => c.id === checklistId);
  const versionId = checklist?.versionId;

  useEffect(() => {
    if (versionId === undefined) return;
    if (!versionId) {
      // Just added, and its version could not be read (024).
      setLoadError("Could not load the questions of the new checklist. Reload the page to choose them.");
      return;
    }
    const controller = new AbortController();
    setQuestions(null);
    setLoadError(null);
    loadQuestions(forms, versionId, controller.signal).then(setQuestions, (err: unknown) => {
      if (!isAbort(err)) setLoadError(problemOf(err).message);
    });
    return () => controller.abort();
  }, [forms, versionId]);

  if (picks.checklists === null) return <p className="ga-notice__meta">You cannot read checklists, so the chosen questions ({value.length}) cannot be changed here.</p>;
  return (
    <>
      <SelectField
        id="custom-question-checklist"
        label="Checklist to choose questions from"
        placeholder="Choose a checklist"
        options={picks.checklists.map((c) => ({ value: c.id, label: c.name }))}
        value={checklistId}
        onChange={(e) => setChecklistId(e.target.value)}
      />
      <AddHere
        host={host}
        kind="checklist"
        onAdded={(item) => {
          onChecklistAdded(item);
          setChecklistId(item.id);
        }}
      />
      {loadError ? <p className="ga-field__error" role="alert">{loadError}</p> : null}
      {checklist && questions === null && !loadError ? <Spinner label="Loading questions" /> : null}
      <PickList
        legend="Questions with an answer that fails"
        options={(questions ?? []).map((q) => ({ id: q.id, label: q.text }))}
        value={value}
        onChange={onChange}
        error={error}
        emptyText={checklist ? "This checklist has no answer that fails." : "Choose a checklist first."}
        missingLabel="Question from another checklist"
      />
    </>
  );
}

function CustomDialog({ item, picks: loaded, onClose, onSaved }: { item: CustomOut | null; picks: Picks; onClose: () => void; onSaved: () => void }) {
  const client = useNotificationsClient();
  const toast = useToast();
  const host = useHost();
  const { picks, more } = useGrowingPicks(loaded);
  const [d, setD] = useState<CustomDraft>(item ? fromCustom(item) : newCustom());
  const [problems, setProblems] = useState<CustomProblems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const set = (patch: Partial<CustomDraft>) => setD((x) => ({ ...x, ...patch }));

  function changeFeature(feature: Feature) {
    set({ feature, trigger: TRIGGERS[feature][0]!.type, escalate: feature === "actions" ? d.escalate : false });
  }

  async function save() {
    const found = customProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    const body = toCustomIn(d);
    try {
      if (item) await unwrap(editCustomApiNotificationsCustomNotificationsCustomIdPut({ client, path: { custom_id: item.id }, body: { ...body, version: item.version } }));
      else await unwrap(createCustomApiNotificationsCustomNotificationsPost({ client, body }));
      toast.show({ tone: "success", message: `${body.name} ${item ? "saved" : "added"}` });
      onSaved();
    } catch (err) {
      const p = problemOf(err);
      const field = SERVER_FIELD[p.code];
      if (field) setProblems({ [field]: p.message });
      else setTopError(p.code === "version_conflict" ? "Someone saved this notification after you opened it. Close and open it again to see their changes." : p.message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = [
    topError ? { message: topError } : null,
    ...Object.entries(problems).map(([k, message]) => (message ? { message, field: `custom-${k}` } : null)),
  ].filter((e): e is FormError => e !== null);

  return (
    <Dialog
      open
      size="lg"
      title={item ? `Change ${item.name}` : "Add custom notification"}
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
      <TextField id="custom-name" label="Name" required value={d.name} error={problems.name} onChange={(e) => set({ name: e.target.value })} />
      <SelectField
        id="custom-feature"
        label="Feature"
        options={[
          { value: "audits", label: "Audits" },
          { value: "actions", label: "Actions" },
        ]}
        value={d.feature}
        onChange={(e) => changeFeature(e.target.value as Feature)}
      />
      <SelectField
        id="custom-trigger"
        label="Send when"
        options={TRIGGERS[d.feature].map((t) => ({ value: t.type, label: t.label }))}
        value={d.trigger}
        onChange={(e) => set({ trigger: e.target.value as CustomDraft["trigger"] })}
      />
      {d.trigger === "score_below" ? (
        <TextField id="custom-value" label="Score below (percent)" type="number" min={0} max={100} step="any" required value={d.value} error={problems.value} onChange={(e) => set({ value: e.target.value })} />
      ) : null}
      {d.trigger === "overdue_days" ? (
        <TextField id="custom-days" label="Days overdue" type="number" min={1} max={365} required value={d.days} error={problems.days} onChange={(e) => set({ days: e.target.value })} />
      ) : null}
      {d.trigger === "failed_question" ? <QuestionPicker picks={picks} onChecklistAdded={more.checklist} value={d.questionIds} onChange={(questionIds) => set({ questionIds })} error={problems.questions} /> : null}
      <fieldset className="ga-picklist">
        <legend>Only for (none chosen means all)</legend>
        <PickList legend="Companies" options={asOptions(picks.companies)} value={d.companyIds} onChange={(companyIds) => set({ companyIds })} emptyText="No companies in your access." />
        <PickList
          legend="Locations"
          options={picks.locations.map((l) => ({ id: l.id, label: l.name, hint: `${l.code}, ${l.companyName}` }))}
          value={d.locationIds}
          onChange={(locationIds) => set({ locationIds })}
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
        {picks.checklists ? <PickList legend="Checklists" options={asOptions(picks.checklists)} value={d.checklistIds} onChange={(checklistIds) => set({ checklistIds })} emptyText="No published checklists."
          add={
            <AddHere
              host={host}
              kind="checklist"
              onAdded={(item) => {
                more.checklist(item);
                setD((x) => ({ ...x, checklistIds: [...x.checklistIds, item.id] }));
              }}
            />
          }
        /> : null}
        {d.feature === "audits" ? <PickList legend="Departments" options={asOptions(picks.departments)} value={d.departmentIds} onChange={(departmentIds) => set({ departmentIds })} emptyText="No departments."
          add={
            <AddHere
              host={host}
              kind="department"
              onAdded={(item) => {
                more.department(item);
                setD((x) => ({ ...x, departmentIds: [...x.departmentIds, item.id] }));
              }}
            />
          }
        /> : null}
      </fieldset>
      <RecipientsField legend="Recipients" idPrefix="custom" value={d.recipients} onChange={(recipients) => set({ recipients })} picks={picks} allowEmails={false} error={problems.recipients} />
      <ChannelChoice value={d.channels} onChange={(channels) => set({ channels })} error={problems.channels} />
      <Checkbox label="On" checked={d.enabled} onChange={(e) => set({ enabled: e.target.checked })} />
      {d.feature === "actions" ? (
        <>
          <Checkbox label="Escalate when the action does not move" checked={d.escalate} onChange={(e) => set({ escalate: e.target.checked })} />
          {d.escalate ? (
            <>
              <TextField id="custom-afterHours" label="Hours without the action moving" type="number" min={1} max={720} required value={d.afterHours} error={problems.afterHours} onChange={(e) => set({ afterHours: e.target.value })} />
              <RecipientsField legend="Escalate to" idPrefix="escalation" value={d.escalation} onChange={(escalation) => set({ escalation })} picks={picks} allowEmails={false} error={problems.escalation} />
            </>
          ) : null}
        </>
      ) : null}
    </Dialog>
  );
}

/** Custom notifications: trigger, scope, recipients, channels and escalation (FR-006-35). */
export function CustomPage() {
  const client = useNotificationsClient();
  const { picks, error: picksError, retry } = usePicks();
  const [editing, setEditing] = useState<{ item: CustomOut | null } | null>(null);
  const [version, setVersion] = useState(0);
  const load = useCallback(
    (archived: boolean, signal: AbortSignal) => unwrap(listCustomApiNotificationsCustomNotificationsGet({ client, signal, query: { archived } })).then((r) => r.items),
    [client],
  );
  const columns: Column<CustomOut>[] = [
    { key: "name", header: "Name", render: (c) => c.name },
    { key: "feature", header: "Feature", render: (c) => FEATURE_LABEL[c.feature] ?? c.feature },
    { key: "trigger", header: "Send when", render: triggerText },
    { key: "recipients", header: "Recipients", render: (c) => describeRecipients(c.recipients, picks) },
    { key: "channels", header: "Channels", render: (c) => channelText(c.channels) },
    { key: "escalation", header: "If nothing moves", render: (c) => (c.escalation ? `Escalates after ${c.escalation.afterHours} h` : "") },
    { key: "status", header: "Status", render: (c) => <Status tone={c.enabled ? "ok" : "quiet"}>{c.enabled ? "On" : "Off"}</Status> },
  ];
  return (
    <>
      <ArchivableList
        title="Custom notifications"
        description="Your own triggers, for the things you never want to miss."
        noun="custom notifications"
        addLabel="Add notification"
        actions={SETTINGS}
        load={load}
        columns={columns}
        archive={(id) => unwrap(archiveCustomApiNotificationsCustomNotificationsCustomIdArchivePost({ client, path: { custom_id: id } }))}
        restore={(id) => unwrap(restoreCustomApiNotificationsCustomNotificationsCustomIdRestorePost({ client, path: { custom_id: id } }))}
        onAdd={() => setEditing({ item: null })}
        onEdit={(c) => setEditing({ item: c })}
        version={version}
        ready={picks !== null}
        archiveMessage="It stops sending."
        restoreMessage="It sends again when its trigger happens."
        notice={picksError ? <ErrorPanel title="Could not load the lists to choose from" message={picksError.message} code={picksError.code} onRetry={retry} /> : null}
      />
      {editing && picks ? (
        <CustomDialog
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
