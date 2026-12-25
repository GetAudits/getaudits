import { useCan, useHost } from "@getaudits/host-contract";
import { Button, Checkbox, Dialog, FormErrors, SelectField, Spinner, TextArea, TextField } from "@getaudits/ui-kit";
import { useAddInPlace } from "@getaudits/ui-parts/add";
import { useEffect, useMemo, useState } from "react";
import { useActionsClient, usePlatformClient } from "../api/client";
import { isAbort, problemOf, unwrap } from "../api/errors";
import {
  createActionApiActionsActionsPost,
  matchConfigurationApiActionsConfigurationsMatchGet,
  matchRuleApiActionsAssigneeRulesMatchGet,
} from "../api/generated/actions/sdk.gen";
import type { ActionOut } from "../api/generated/actions/types.gen";
import { actionPicksApiPlatformActionPicksGet } from "../api/generated/platform/sdk.gen";
import type { ActionPicksOut } from "../api/generated/platform/types.gen";
import {
  check,
  defaultPriority,
  dueFor,
  fieldsOf,
  fromRule,
  missingToProblems,
  toBody,
  type AuditSource,
  type ConfigurationOut,
  type Draft,
  type Person,
  type Problems,
  type SetupField,
} from "./raiseModel";

export type RaiseDialogProps = {
  open: boolean;
  onClose: () => void;
  /** Called with the new action after it is raised. */
  onRaised: (action: ActionOut) => void;
  /** The audit question it is raised from; absent for an ad hoc action (FR-006-02). */
  source?: AuditSource | null;
};

const EMPTY: Draft = { title: "", description: "", locationId: "", priorityId: "", due: "", assignees: [], custom: {} };
const EMAIL = /^[^@\s]+@[^@\s]+$/;

/**
 * Create action (FR-006-01, 02): from an audit question or ad hoc at a location in scope. The
 * configuration that applies sets the priorities, due time, shown and required fields, and who
 * may be assigned; the assignee rule for the place fills the assignees (FR-006-24).
 */
export function RaiseDialog({ open, onClose, onRaised, source = null }: RaiseDialogProps) {
  const actions = useActionsClient();
  const platform = usePlatformClient();
  const host = useHost();
  const company = host.company;
  const [config, setConfig] = useState<ConfigurationOut | null>(null);
  const [picks, setPicks] = useState<ActionPicksOut | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft>(EMPTY);
  const [dueTouched, setDueTouched] = useState(false);
  const [problems, setProblems] = useState<Problems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [person, setPerson] = useState("");
  const [outsider, setOutsider] = useState({ name: "", email: "" });
  const [outsiderError, setOutsiderError] = useState<string | null>(null);

  const locationId = source?.locationId ?? draft.locationId;
  const location = picks?.locations.find((l) => l.id === locationId);
  const timeZone = source?.timeZone ?? location?.timeZone ?? "UTC";
  const fields: SetupField[] = picks?.fields ?? [];
  const shown = fieldsOf(config);

  // The configuration, then the picks with its custom fields.
  useEffect(() => {
    if (!open) return;
    const abort = new AbortController();
    setDraft(EMPTY);
    setDueTouched(false);
    setProblems({});
    setTopError(null);
    setLoadError(null);
    setConfig(null);
    setPicks(null);
    (async () => {
      const query = source ? { checklistId: source.checklistId, departmentIds: source.departmentIds } : {};
      const found = (await unwrap(matchConfigurationApiActionsConfigurationsMatchGet({ client: actions, signal: abort.signal, query }))) ?? null;
      const ids = found?.settings.customFields ?? [];
      const loaded = await unwrap(
        actionPicksApiPlatformActionPicksGet({
          client: platform,
          signal: abort.signal,
          query: { companyId: company.id, ...(ids.length ? { fieldIds: ids } : {}) },
        }),
      );
      setConfig(found);
      setPicks(loaded);
      const priority = defaultPriority(found);
      const custom: Record<string, string | string[]> = {};
      for (const f of loaded.fields ?? []) if (f.defaultValue) custom[f.id] = f.fieldType === "multi_choice" ? [f.defaultValue] : f.defaultValue;
      setDraft((d) => ({ ...d, priorityId: priority?.id ?? "", custom }));
    })().catch((err: unknown) => {
      if (!isAbort(err)) setLoadError(problemOf(err).message);
    });
    return () => abort.abort();
  }, [open, source, actions, platform, company.id]);

  // The assignee rule for the place fills the assignees (FR-006-24).
  useEffect(() => {
    if (!open || !locationId || !picks) return;
    const abort = new AbortController();
    unwrap(
      matchRuleApiActionsAssigneeRulesMatchGet({
        client: actions,
        signal: abort.signal,
        query: { locationId, ...(source ? { checklistId: source.checklistId } : {}) },
      }),
    ).then(
      (rule) => setDraft((d) => ({ ...d, assignees: fromRule(rule ?? null) })),
      () => undefined,
    );
    return () => abort.abort();
  }, [open, locationId, source, actions, picks]);

  // The due time follows the priority until the person picks one themselves.
  const priority = config?.settings.priorityChoices.find((p) => p.id === draft.priorityId) ?? null;
  useEffect(() => {
    if (dueTouched || !priority || !shown.dueDate || !locationId) return;
    setDraft((d) => ({ ...d, due: dueFor(priority, timeZone) }));
  }, [priority?.id, timeZone, dueTouched, locationId]);

  const people = useMemo(
    () => (picks?.users ?? []).filter((u) => !draft.assignees.some((a) => a.userId === u.id)),
    [picks, draft.assignees],
  );

  const set = (patch: Partial<Draft>) => setDraft((d) => ({ ...d, ...patch }));
  const addPerson = (id: string) => {
    const user = picks?.users.find((u) => u.id === id);
    if (!user) return;
    set({ assignees: shown.multiple ? [...draft.assignees, { userId: user.id, name: user.name }] : [{ userId: user.id, name: user.name }] });
    setPerson("");
  };
  const addOutsider = () => {
    const email = outsider.email.trim().toLowerCase();
    const name = outsider.name.trim() || email;
    if (!EMAIL.test(email)) {
      setOutsiderError("Enter an email address.");
      return;
    }
    if (draft.assignees.some((a) => a.email === email)) {
      setOutsiderError("This person is already assigned.");
      return;
    }
    setOutsiderError(null);
    const next: Person = { email, name };
    set({ assignees: shown.multiple ? [...draft.assignees, next] : [next] });
    setOutsider({ name: "", email: "" });
  };
  const removePerson = (p: Person) => set({ assignees: draft.assignees.filter((a) => a !== p) });

  const submit = async () => {
    const found = check(draft, source, config, fields, timeZone);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setBusy(true);
    try {
      const action = await unwrap(createActionApiActionsActionsPost({ client: actions, body: toBody(draft, source, config, fields, timeZone) }));
      onRaised(action);
    } catch (err) {
      const problem = problemOf(err);
      const details = problem.details as { fields?: string[] } | undefined;
      if (problem.code === "missing_fields" && details?.fields) setProblems(missingToProblems(details.fields));
      else if (Object.keys(problem.fieldErrors).length) setProblems(problem.fieldErrors);
      setTopError(problem.message);
    } finally {
      setBusy(false);
    }
  };

  const addLocation = useAddInPlace(host, {
    allowed: useCan("location:portal:create"),
    remote: "configuration",
    exposed: "AddLocation",
    label: "Add location",
    props: { companyId: company.id },
    onAdded: (item) => {
      set({ locationId: item.id });
      const ids = config?.settings.customFields ?? [];
      unwrap(
        actionPicksApiPlatformActionPicksGet({ client: platform, query: { companyId: company.id, ...(ids.length ? { fieldIds: ids } : {}) } }),
      ).then(setPicks, (err: unknown) => setTopError(`"${item.name}" was added, but the list could not be read again. ${problemOf(err).message}`));
    },
  });

  const errors = Object.values(problems).map((message) => ({ message }));

  return (
    <Dialog
      open={open}
      title={source ? "Raise action" : "Create action"}
      onClose={onClose}
      dismissDisabled={busy}
      size="lg"
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button onClick={() => void submit()} disabled={busy || !picks}>
            {source ? "Raise action" : "Create action"}
          </Button>
        </>
      }
    >
      {loadError ? (
        <p role="alert" className="ga-actions-error">
          Could not open the form. {loadError}
        </p>
      ) : !picks ? (
        <Spinner label="Loading" />
      ) : (
        <form
          className="ga-actions-form"
          noValidate
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          {errors.length ? <FormErrors title={topError ?? "Please check these fields"} errors={errors} /> : null}
          {topError && !errors.length ? (
            <p role="alert" className="ga-actions-error">
              {topError}
            </p>
          ) : null}
          {source ? (
            <dl className="ga-facts">
              <div>
                <dt>Audit</dt>
                <dd>
                  {source.reportNo}, {source.checklistName}
                </dd>
              </div>
              <div>
                <dt>Location</dt>
                <dd>{source.locationName}</dd>
              </div>
              <div>
                <dt>Question</dt>
                <dd>{source.questionText}</dd>
              </div>
            </dl>
          ) : (
            <>
              <TextField label="Title" required maxLength={200} value={draft.title} error={problems.title} onChange={(e) => set({ title: e.target.value })} />
              <SelectField
                label="Location"
                required
                placeholder="Choose a location"
                value={draft.locationId}
                error={problems.locationId}
                options={picks.locations.map((l) => ({ value: l.id, label: l.name }))}
                onChange={(e) => set({ locationId: e.target.value })}
              />
              {!picks.locations.length ? (
                <p>
                  You have no locations in {company.name} to raise actions at.{addLocation.button ? "" : " Ask an administrator to add one."}
                </p>
              ) : null}
              {addLocation.button}
            </>
          )}
          {config ? <p className="ga-actions-hint">Action type: {config.actionType}</p> : null}
          {shown.description ? (
            <TextArea
              label="Description"
              required={shown.mandatory.has("description")}
              maxLength={4000}
              value={draft.description}
              error={problems.description}
              onChange={(e) => set({ description: e.target.value })}
            />
          ) : null}
          {shown.priority && config ? (
            <SelectField
              label="Priority"
              value={draft.priorityId}
              options={config.settings.priorityChoices.map((p) => ({ value: p.id, label: p.label }))}
              onChange={(e) => set({ priorityId: e.target.value })}
            />
          ) : null}
          {shown.dueDate ? (
            <TextField
              label={`Due (${timeZone})`}
              type="datetime-local"
              required={shown.mandatory.has("due_date")}
              value={draft.due}
              error={problems.due}
              onChange={(e) => {
                setDueTouched(true);
                set({ due: e.target.value });
              }}
            />
          ) : null}
          {shown.assignees ? (
            <fieldset className="ga-actions-assignees">
              <legend>Assignees</legend>
              {draft.assignees.length ? (
                <ul>
                  {draft.assignees.map((p) => (
                    <li key={p.userId ?? p.email}>
                      {p.name}
                      {p.email ? ` (${p.email})` : ""}
                      {shown.choose ? (
                        <Button variant="ghost" size="sm" aria-label={`Remove ${p.name}`} onClick={() => removePerson(p)}>
                          Remove
                        </Button>
                      ) : null}
                    </li>
                  ))}
                </ul>
              ) : (
                <p>{shown.choose ? "Nobody yet." : "No assignee rule names anyone here."}</p>
              )}
              {problems.assignees ? (
                <p className="ga-actions-error" role="alert">
                  {problems.assignees}
                </p>
              ) : null}
              {shown.choose ? (
                <>
                  <SelectField
                    label="Add a person"
                    placeholder="Choose a person"
                    value={person}
                    options={people.map((u) => ({ value: u.id, label: u.email ? `${u.name} (${u.email})` : u.name }))}
                    onChange={(e) => addPerson(e.target.value)}
                  />
                  {shown.thirdParty ? (
                    <div className="ga-actions-outsider">
                      <TextField label="Name of someone outside GetAudits" value={outsider.name} onChange={(e) => {
                        const typed = e.target.value;
                        setOutsider((o) => ({ ...o, name: typed }));
                      }} />
                      <TextField
                        label="Their email"
                        type="email"
                        value={outsider.email}
                        error={outsiderError ?? undefined}
                        onChange={(e) => {
                          const typed = e.target.value;
                          setOutsider((o) => ({ ...o, email: typed }));
                        }}
                      />
                      <Button variant="secondary" size="sm" onClick={addOutsider}>
                        Add by email
                      </Button>
                    </div>
                  ) : null}
                </>
              ) : (
                <p className="ga-actions-hint">This action type takes its assignees from the assignee rules.</p>
              )}
            </fieldset>
          ) : null}
          {fields.map((f) => (
            <CustomField
              key={f.id}
              field={f}
              required={shown.mandatory.has(f.id)}
              value={draft.custom[f.id]}
              error={problems[`custom.${f.id}`]}
              onChange={(v) => set({ custom: { ...draft.custom, [f.id]: v } })}
            />
          ))}
        </form>
      )}
      {addLocation.dialog}
    </Dialog>
  );
}

function CustomField({
  field,
  required,
  value,
  error,
  onChange,
}: {
  field: SetupField;
  required: boolean;
  value: string | string[] | undefined;
  error?: string;
  onChange: (v: string | string[]) => void;
}) {
  const label = field.displayName || field.fieldName;
  if (field.fieldType === "single_choice") {
    return (
      <SelectField
        label={label}
        required={required}
        placeholder="Choose"
        value={typeof value === "string" ? value : ""}
        error={error}
        options={field.options.map((o) => ({ value: o, label: o }))}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  if (field.fieldType === "multi_choice") {
    const chosen = Array.isArray(value) ? value : [];
    return (
      <fieldset className="ga-actions-choices">
        <legend>
          {label}
          {required ? " (required)" : ""}
        </legend>
        {field.options.map((o) => (
          <Checkbox
            key={o}
            label={o}
            checked={chosen.includes(o)}
            onChange={(e) => onChange(e.target.checked ? [...chosen, o] : chosen.filter((c) => c !== o))}
          />
        ))}
        {error ? (
          <p className="ga-actions-error" role="alert">
            {error}
          </p>
        ) : null}
      </fieldset>
    );
  }
  return (
    <TextField
      label={label}
      required={required}
      type={field.fieldType === "number" ? "number" : field.fieldType === "email" ? "email" : "text"}
      maxLength={field.fieldType === "text" ? 1000 : undefined}
      value={typeof value === "string" ? value : ""}
      error={error}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}
