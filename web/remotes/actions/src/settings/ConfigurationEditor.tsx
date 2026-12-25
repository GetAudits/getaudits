import { AddHere, useMore } from "@getaudits/ui-parts/add-here";
import { useCan, useHost } from "@getaudits/host-contract";
import {
  Button,
  Checkbox,
  EmptyState,
  ErrorPanel,
  FormErrors,
  PageHeader,
  SelectField,
  Spinner,
  TextArea,
  TextField,
  useToast,
  type FormError,
} from "@getaudits/ui-kit";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link, useNavigate, useParams } from "react-router";
import { useActionsClient } from "../api/client";
import { isAbort, problemOf, type ApiProblem } from "../api/errors";
import { SETTINGS } from "../features";
import { ChangeLog } from "../shared/ChangeLog";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { configurationLog, createConfiguration, getConfiguration, updateConfiguration } from "./settingsApi";
import {
  APPLY_LABEL,
  AUDIENCE_LABEL,
  checkConfiguration,
  EVIDENCE_LABEL,
  fromConfiguration,
  newConfiguration,
  priorityId,
  RESOLUTION_LABEL,
  SCOPE_LABEL,
  SYSTEM_FIELD_LABEL,
  SYSTEM_FIELDS,
  toConfigurationIn,
  withDefaultPriority,
  type ConfigurationDraft,
  type ConfigurationOut,
  type ConfigurationProblems,
  type FullSettings,
} from "./settingsModel";
import { useSettingPicks } from "./useSettingPicks";

const UNITS = [
  { value: "hours", label: "hours" },
  { value: "days", label: "days" },
  { value: "weeks", label: "weeks" },
];

function Section({ legend, children }: { legend: string; children: ReactNode }) {
  return (
    <fieldset className="ga-settings-section">
      <legend>{legend}</legend>
      {children}
    </fieldset>
  );
}

/** A group of checkboxes that edits one list of values. */
function Choices<V extends string>({
  legend,
  labels,
  value,
  onChange,
  error,
}: {
  legend: string;
  labels: Record<V, string>;
  value: V[];
  onChange: (next: V[]) => void;
  error?: string;
}) {
  return (
    <fieldset className="ga-settings-choices">
      <legend>{legend}</legend>
      {(Object.keys(labels) as V[]).map((v) => (
        <Checkbox
          key={v}
          label={labels[v]}
          checked={value.includes(v)}
          onChange={(e) => onChange(e.target.checked ? [...value, v] : value.filter((x) => x !== v))}
        />
      ))}
      {error ? (
        <p className="ga-field__error" role="alert">
          {error}
        </p>
      ) : null}
    </fieldset>
  );
}

const PROBLEM_FIELD: Record<keyof ConfigurationProblems, string> = {
  name: "config-name",
  actionType: "config-type",
  description: "config-description",
  scope: "config-scope",
  priorities: "config-priorities",
  priorityRows: "config-priorities",
  mandatoryFields: "config-fields",
  reopen: "config-reopen",
  extensions: "config-extensions",
};

/**
 * The configuration editor (FR-006-23): every setting the service keeps, checked before saving
 * with the service's own rules. Saving an existing configuration makes a new version; a save
 * from an out-of-date copy is refused and says so.
 */
export function ConfigurationEditor({ root }: { root: string }) {
  const { configurationId } = useParams();
  const creating = !configurationId || configurationId === "new";
  const client = useActionsClient();
  const toast = useToast();
  const navigate = useNavigate();
  const mayWrite = useCan(creating ? SETTINGS.create : SETTINGS.edit);
  const { picks, error: picksError, retry: retryPicks } = useSettingPicks();
  const host = useHost();
  const [departments, moreDepartment] = useMore(picks?.departments ?? []);
  const [checklists, moreChecklist] = useMore(picks?.checklists ?? []);
  const [fields, moreField] = useMore(picks?.fields ?? []);
  const [loaded, setLoaded] = useState<ConfigurationOut | null>(null);
  const [loadError, setLoadError] = useState<ApiProblem | null>(null);
  const [draft, setDraft] = useState<ConfigurationDraft | null>(creating ? newConfiguration() : null);
  const [problems, setProblems] = useState<ConfigurationProblems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [showLog, setShowLog] = useState(false);
  const log = useMemo(() => (configurationId && !creating ? configurationLog(client, configurationId) : null), [client, configurationId, creating]);

  useEffect(() => {
    if (creating || !configurationId) return;
    const controller = new AbortController();
    setLoadError(null);
    getConfiguration(client, configurationId, controller.signal).then(
      (c) => {
        setLoaded(c);
        setDraft(fromConfiguration(c));
      },
      (err: unknown) => {
        if (!isAbort(err)) setLoadError(problemOf(err));
      },
    );
    return () => controller.abort();
  }, [client, configurationId, creating]);

  if (loadError) {
    return loadError.status === 404 ? (
      <EmptyState title="Configuration not found" action={<Link to={`${root}settings`}>Go to action settings</Link>} />
    ) : (
      <ErrorPanel title="Could not load the configuration" message={loadError.message} code={loadError.code} onRetry={() => navigate(0)} />
    );
  }
  if (!draft) return <Spinner label="Loading configuration" />;

  const d = draft;
  const s = d.settings;
  const archived = loaded?.status === "archived";
  const readOnly = !mayWrite || archived;
  const set = (patch: Partial<ConfigurationDraft>) => setDraft({ ...d, ...patch });
  const setS = (patch: Partial<FullSettings>) => setDraft({ ...d, settings: { ...s, ...patch } });

  const fieldName = (id: string) => fields.find((f) => f.id === id)?.name ?? "A custom field";
  const shownFields: { id: string; label: string }[] = [
    ...s.systemFields.map((f) => ({ id: f, label: SYSTEM_FIELD_LABEL[f] })),
    ...s.customFields.map((f) => ({ id: f, label: fieldName(f) })),
  ];

  async function save() {
    const found = checkConfiguration(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    try {
      const saved = creating ? await createConfiguration(client, toConfigurationIn(d)) : await updateConfiguration(client, loaded!.id, toConfigurationIn(d, loaded!.version));
      toast.show({ tone: "success", message: creating ? `${saved.name} added` : `${saved.name} saved as version ${saved.version}` });
      if (creating) {
        navigate(`${root}settings/${saved.id}`, { replace: true });
      } else {
        setLoaded(saved);
        setDraft(fromConfiguration(saved));
      }
    } catch (err) {
      const p = problemOf(err);
      if (p.code === "name_taken") setProblems({ name: p.message });
      else setTopError(p.code === "version_conflict" ? `${p.message}.` : p.message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = (Object.entries(problems) as [keyof ConfigurationProblems, string][]).map(([k, message]) => ({
    message,
    field: PROBLEM_FIELD[k],
  }));

  const updatePriority = (i: number, patch: Partial<FullSettings["priorityChoices"][number]>) =>
    setS({ priorityChoices: s.priorityChoices.map((p, j) => (j === i ? { ...p, ...patch } : p)) });

  return (
    <>
      <PageHeader title={creating ? "Add configuration" : `Configuration: ${loaded?.name ?? ""}`} />
      <p>
        <Link data-back to={`${root}settings`}>Back to action settings</Link>
        {loaded ? ` · Version ${loaded.version}${loaded.isDefault ? " · Default" : ""}${archived ? " · Archived: restore it to change it" : ""}` : null}
      </p>
      {picksError ? (
        <ErrorPanel title="Could not load the lists to choose from" message={picksError.message} code={picksError.code} onRetry={retryPicks} />
      ) : null}
      {errors.length || topError ? (
        <FormErrors
          title={errors.length ? "Please check these settings" : "Could not save"}
          errors={topError ? [{ message: topError }, ...errors] : errors}
        />
      ) : null}
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault();
          void save();
        }}
      >
        <fieldset disabled={readOnly || saving} className="ga-settings-form">
          <Section legend="Details">
            <TextField id="config-name" label="Name" required value={d.name} maxLength={100} error={problems.name} onChange={(e) => set({ name: e.target.value })} />
            <TextField
              id="config-type"
              label="Action type"
              required
              value={d.actionType}
              maxLength={100}
              hint="For example Corrective or Preventive"
              error={problems.actionType}
              onChange={(e) => set({ actionType: e.target.value })}
            />
            <TextArea id="config-description" label="Description" value={d.description} maxLength={1000} error={problems.description} onChange={(e) => set({ description: e.target.value })} />
            <SelectField
              label="Apply mode"
              value={d.applyMode}
              options={Object.entries(APPLY_LABEL).map(([value, label]) => ({ value, label }))}
              onChange={(e) => set({ applyMode: e.target.value as ConfigurationDraft["applyMode"] })}
            />
          </Section>

          <Section legend="Scope">
            <SelectField
              id="config-scope"
              label="Applies to"
              value={d.scope}
              error={problems.scope}
              options={Object.entries(SCOPE_LABEL).map(([value, label]) => ({ value, label }))}
              onChange={(e) => set({ scope: e.target.value as ConfigurationDraft["scope"] })}
            />
            {d.scope === "departments" ? (
              <PickList
                legend="Departments"
                options={departments.map((x) => ({ id: x.id, label: x.name }))}
                value={d.scopeDepartmentIds}
                onChange={(ids) => set({ scopeDepartmentIds: ids })}
                emptyText="No active departments."
                add={
                  <AddHere
                    host={host}
                    kind="department"
                    onAdded={(item) => {
                      moreDepartment({ id: item.id, name: item.name });
                      set({ scopeDepartmentIds: [...d.scopeDepartmentIds, item.id] });
                    }}
                  />
                }
              />
            ) : null}
            {d.scope === "checklists" ? (
              picks && picks.checklists === null ? (
                <p role="note">You cannot see checklists, so you cannot change which checklists this covers.</p>
              ) : (
                <PickList
                  legend="Checklists"
                  options={checklists.map((x) => ({ id: x.id, label: x.name }))}
                  value={d.scopeChecklistIds}
                  onChange={(ids) => set({ scopeChecklistIds: ids })}
                  emptyText="No published checklists."
                  add={
                    <AddHere
                      host={host}
                      kind="checklist"
                      onAdded={(item) => {
                        moreChecklist({ id: item.id, name: item.name });
                        set({ scopeChecklistIds: [...d.scopeChecklistIds, item.id] });
                      }}
                    />
                  }
                />
              )
            ) : null}
          </Section>

          <Section legend="Priority and due date">
            <Checkbox label="Use priority" checked={s.usePriority} onChange={(e) => setS({ usePriority: e.target.checked })} />
            <Checkbox label="Include a due date" checked={s.includeDueDate} onChange={(e) => setS({ includeDueDate: e.target.checked })} />
            <table className="ga-settings-priorities" id="config-priorities" aria-describedby={problems.priorityRows ? "config-priority-error" : undefined}>
              <caption>Priority choices: the due date is filled from the chosen priority</caption>
              <thead>
                <tr>
                  <th scope="col">Label</th>
                  <th scope="col">Colour</th>
                  <th scope="col">Due in</th>
                  <th scope="col">Unit</th>
                  <th scope="col">Default</th>
                  <th scope="col">
                    <span className="ga-visually-hidden">Remove</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {s.priorityChoices.map((p, i) => (
                  <tr key={`${p.id}-${i}`}>
                    <td>
                      <input
                        className="ga-input"
                        aria-label={`Label of priority ${i + 1}`}
                        value={p.label}
                        maxLength={40}
                        onChange={(e) => updatePriority(i, { label: e.target.value })}
                      />
                    </td>
                    <td>
                      <input type="color" aria-label={`Colour of priority ${i + 1}`} value={p.color} onChange={(e) => updatePriority(i, { color: e.target.value })} />
                    </td>
                    <td>
                      <input
                        className="ga-input"
                        type="number"
                        min={1}
                        max={1000}
                        aria-label={`Due in, priority ${i + 1}`}
                        value={Number.isNaN(p.dueInValue) ? "" : p.dueInValue}
                        onChange={(e) => updatePriority(i, { dueInValue: e.target.valueAsNumber })}
                      />
                    </td>
                    <td>
                      <select
                        className="ga-input"
                        aria-label={`Unit, priority ${i + 1}`}
                        value={p.dueInUnit}
                        onChange={(e) => updatePriority(i, { dueInUnit: e.target.value as "hours" | "days" | "weeks" })}
                      >
                        {UNITS.map((u) => (
                          <option key={u.value} value={u.value}>
                            {u.label}
                          </option>
                        ))}
                      </select>
                    </td>
                    <td>
                      <input
                        type="radio"
                        name="default-priority"
                        aria-label={`Priority ${i + 1} is the default`}
                        checked={!!p.isDefault}
                        onChange={() => setS({ priorityChoices: withDefaultPriority(s.priorityChoices, p.id) })}
                      />
                    </td>
                    <td>
                      <Button
                        size="sm"
                        variant="secondary"
                        aria-label={`Remove priority ${i + 1}`}
                        disabled={s.priorityChoices.length <= 1}
                        onClick={() => setS({ priorityChoices: s.priorityChoices.filter((_, j) => j !== i) })}
                      >
                        Remove
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {problems.priorities || problems.priorityRows ? (
              <p id="config-priority-error" className="ga-field__error" role="alert">
                {[problems.priorities, problems.priorityRows].filter(Boolean).join(" ")}
              </p>
            ) : null}
            <Button
              variant="secondary"
              disabled={s.priorityChoices.length >= 10}
              onClick={() => {
                const label = `Priority ${s.priorityChoices.length + 1}`;
                setS({
                  priorityChoices: [
                    ...s.priorityChoices,
                    { id: priorityId(label, s.priorityChoices.map((p) => p.id)), label, color: "#455a64", dueInValue: 1, dueInUnit: "days", isDefault: false },
                  ],
                });
              }}
            >
              Add priority
            </Button>
          </Section>

          <Section legend="Fields">
            <div id="config-fields">
              <Choices
                legend="System fields shown"
                labels={SYSTEM_FIELD_LABEL}
                value={s.systemFields}
                onChange={(systemFields) => setS({ systemFields, mandatoryFields: s.mandatoryFields.filter((f) => systemFields.includes(f as never) || s.customFields.includes(f)) })}
              />
              <PickList
                legend="Custom fields"
                options={fields.map((f) => ({ id: f.id, label: f.name, hint: f.fieldType.replace(/_/g, " ") }))}
                value={s.customFields}
                onChange={(customFields) =>
                  setS({ customFields, mandatoryFields: s.mandatoryFields.filter((f) => customFields.includes(f) || (SYSTEM_FIELDS as readonly string[]).includes(f)) })
                }
                emptyText="No active custom fields."
                add={
                  <AddHere
                    host={host}
                    kind="customField"
                    onAdded={(item) => {
                      moreField({ id: item.id, name: item.name, fieldType: item.detail?.fieldType ?? "" });
                      setS({ customFields: [...s.customFields, item.id] });
                    }}
                  />
                }
              />
              <Choices
                legend="Mandatory fields"
                labels={Object.fromEntries(shownFields.map((f) => [f.id, f.label])) as Record<string, string>}
                value={s.mandatoryFields}
                onChange={(mandatoryFields) => setS({ mandatoryFields })}
                error={problems.mandatoryFields}
              />
            </div>
          </Section>

          <Section legend="Before submitting">
            <Choices legend="Evidence required" labels={EVIDENCE_LABEL} value={s.evidenceRequirements} onChange={(evidenceRequirements) => setS({ evidenceRequirements })} />
            <Choices
              legend="Resolution fields to fill"
              labels={RESOLUTION_LABEL}
              value={s.resolutionRequirements}
              onChange={(resolutionRequirements) => setS({ resolutionRequirements })}
            />
          </Section>

          <Section legend="Review and reopening">
            <Checkbox
              label="The person who raised an action may also close or reject it"
              checked={s.raisersMayReview}
              onChange={(e) => setS({ raisersMayReview: e.target.checked })}
            />
            <div id="config-reopen">
              <Checkbox label="Closed actions can be reopened" checked={s.allowReopen} onChange={(e) => setS({ allowReopen: e.target.checked })} />
              {s.allowReopen ? (
                <Choices
                  legend="Who may reopen"
                  labels={{ granted: "People granted Reopen", raiser: "The person who raised it" }}
                  value={s.reopenPermissions}
                  onChange={(reopenPermissions) => setS({ reopenPermissions })}
                  error={problems.reopen}
                />
              ) : null}
            </div>
          </Section>

          <Section legend="Due date extensions">
            <div id="config-extensions">
              <Checkbox
                label="Assignees can ask for a later due date"
                checked={s.allowExtensionRequests}
                onChange={(e) => setS({ allowExtensionRequests: e.target.checked, allowThirdPartyExtensions: e.target.checked && s.allowThirdPartyExtensions })}
              />
              {s.allowExtensionRequests ? (
                <>
                  <Checkbox
                    label="People outside GetAudits can ask too"
                    checked={s.allowThirdPartyExtensions}
                    onChange={(e) => setS({ allowThirdPartyExtensions: e.target.checked })}
                  />
                  <PickList
                    legend="Approvers (none chosen: people granted Approve extension decide)"
                    options={(picks?.people ?? []).map((p) => ({ id: p.id, label: p.name, hint: p.email ?? undefined }))}
                    value={s.extensionApprovers}
                    onChange={(extensionApprovers) => setS({ extensionApprovers: extensionApprovers.slice(0, 50) })}
                  />
                </>
              ) : null}
              {problems.extensions ? (
                <p className="ga-field__error" role="alert">
                  {problems.extensions}
                </p>
              ) : null}
            </div>
          </Section>

          <Section legend="Notifications">
            <Choices legend="Who is told about comments and changes" labels={AUDIENCE_LABEL} value={s.mentionAudiences} onChange={(mentionAudiences) => setS({ mentionAudiences })} />
          </Section>

          <Section legend="Repeat detection">
            <Checkbox
              label="Mark an action as a repeat when the same question failed recently at the same location"
              checked={s.repeatDetectionRules.enabled}
              onChange={(e) => setS({ repeatDetectionRules: { ...s.repeatDetectionRules, enabled: e.target.checked } })}
            />
            {s.repeatDetectionRules.enabled ? (
              <>
                <SelectField
                  label="Look back by"
                  value={s.repeatDetectionRules.windowMode}
                  options={[
                    { value: "days", label: "Days" },
                    { value: "audits", label: "Audits" },
                  ]}
                  onChange={(e) => setS({ repeatDetectionRules: { ...s.repeatDetectionRules, windowMode: e.target.value as "days" | "audits" } })}
                />
                {s.repeatDetectionRules.windowMode === "days" ? (
                  <TextField
                    type="number"
                    label="Number of days (1 to 365)"
                    min={1}
                    max={365}
                    value={s.repeatDetectionRules.windowDays}
                    onChange={(e) => setS({ repeatDetectionRules: { ...s.repeatDetectionRules, windowDays: Math.min(365, Math.max(1, e.target.valueAsNumber || 1)) } })}
                  />
                ) : (
                  <TextField
                    type="number"
                    label="Number of audits (1 to 100)"
                    min={1}
                    max={100}
                    value={s.repeatDetectionRules.windowAudits}
                    onChange={(e) => setS({ repeatDetectionRules: { ...s.repeatDetectionRules, windowAudits: Math.min(100, Math.max(1, e.target.valueAsNumber || 1)) } })}
                  />
                )}
                <Checkbox
                  label="Raise the priority of a repeat"
                  checked={s.repeatDetectionRules.raisePriorityOnRepeat}
                  onChange={(e) => setS({ repeatDetectionRules: { ...s.repeatDetectionRules, raisePriorityOnRepeat: e.target.checked } })}
                />
              </>
            ) : null}
          </Section>

          <Section legend="Assignment">
            <Checkbox
              label="An action can have several assignees"
              checked={s.assignmentRules.allowMultipleAssignees}
              onChange={(e) => setS({ assignmentRules: { ...s.assignmentRules, allowMultipleAssignees: e.target.checked } })}
            />
            <Checkbox
              label="Assign people outside GetAudits by email"
              checked={s.assignmentRules.allowIndependentActions}
              onChange={(e) => setS({ assignmentRules: { ...s.assignmentRules, allowIndependentActions: e.target.checked } })}
            />
            <Checkbox
              label="Choose assignees while raising (otherwise the assignee rules choose)"
              checked={s.assignmentRules.createAssigneesWhileRaising}
              onChange={(e) => setS({ assignmentRules: { ...s.assignmentRules, createAssigneesWhileRaising: e.target.checked } })}
            />
            <Checkbox
              label="Allow actions with nobody assigned"
              checked={s.assignmentRules.allowCreatingWithoutAssignee}
              onChange={(e) => setS({ assignmentRules: { ...s.assignmentRules, allowCreatingWithoutAssignee: e.target.checked } })}
            />
          </Section>

          <Section legend="Duplicates">
            <SelectField
              label="When an open action exists for the same audit question"
              value={s.duplicateRules.modeOnExistingAction}
              options={[
                { value: "skip", label: "Do not raise another" },
                { value: "link", label: "Raise it and link it to the open one" },
              ]}
              onChange={(e) => setS({ duplicateRules: { ...s.duplicateRules, modeOnExistingAction: e.target.value as "skip" | "link" } })}
            />
            <Checkbox
              label="A passed re-inspection can verify the open action"
              checked={s.duplicateRules.allowVerificationByReinspection}
              onChange={(e) => setS({ duplicateRules: { ...s.duplicateRules, allowVerificationByReinspection: e.target.checked } })}
            />
          </Section>
        </fieldset>
        <div className="ga-settings-actions">
          {readOnly ? null : (
            <Button type="submit" disabled={saving}>
              {saving ? "Saving" : creating ? "Add configuration" : "Save"}
            </Button>
          )}
          <Button variant="secondary" onClick={() => navigate(`${root}settings`)}>
            {readOnly ? "Back" : "Cancel"}
          </Button>
        </div>
      </form>
      {log ? (
        <section aria-label="Change log of this configuration">
          {showLog ? (
            <ChangeLog caption="Change log of this configuration" load={log} />
          ) : (
            <Button variant="secondary" onClick={() => setShowLog(true)}>
              Show change log
            </Button>
          )}
        </section>
      ) : null}
    </>
  );
}
