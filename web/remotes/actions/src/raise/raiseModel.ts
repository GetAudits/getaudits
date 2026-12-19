import type {
  ConfigurationOut,
  PriorityChoice,
  RaiseIn,
  RuleOut,
} from "../api/generated/actions/types.gen";
import type { SetupField } from "../api/generated/platform/types.gen";
import { fromZoneInput, toZoneInput } from "../shared/zoneTime";

export type { ConfigurationOut, PriorityChoice, RuleOut, SetupField };

/** The audit question an action is raised from (FR-006-01); absent for an ad hoc action. */
export type AuditSource = {
  auditId: string;
  questionId: string;
  questionText: string;
  locationId: string;
  locationName: string;
  timeZone: string;
  checklistId: string;
  checklistName: string;
  versionId: string;
  departmentIds: string[];
  reportNo: string;
  auditDate: string;
};

/** A person in GetAudits, or a third party by email (FR-006-20). */
export type Person = { userId?: string; email?: string; name: string };

export type Draft = {
  title: string;
  description: string;
  locationId: string;
  priorityId: string;
  /** `YYYY-MM-DDTHH:MM` in the location's time zone. */
  due: string;
  assignees: Person[];
  custom: Record<string, string | string[]>;
};

const UNIT_MS = { hours: 3_600_000, days: 86_400_000, weeks: 7 * 86_400_000 } as const;

/** The due time a priority sets, from now (FR-006-01). */
export function dueFor(choice: PriorityChoice, timeZone: string, now: Date = new Date()): string {
  return toZoneInput(new Date(now.getTime() + choice.dueInValue * UNIT_MS[choice.dueInUnit]), timeZone);
}

export function defaultPriority(config: ConfigurationOut | null): PriorityChoice | null {
  if (!config || config.settings.usePriority === false) return null;
  const choices = config.settings.priorityChoices;
  return choices.find((p) => p.isDefault) ?? choices[0] ?? null;
}

/** Which fields the configuration shows and requires (FR-006-23). */
export function fieldsOf(config: ConfigurationOut | null) {
  const s = config?.settings;
  const shown = new Set<string>(s?.systemFields ?? ["description", "priority", "due_date", "assignees"]);
  const mandatory = new Set<string>(s?.mandatoryFields ?? []);
  const rules = s?.assignmentRules;
  return {
    description: shown.has("description"),
    priority: shown.has("priority") && s?.usePriority !== false && (s?.priorityChoices.length ?? 0) > 0,
    dueDate: s?.includeDueDate !== false && shown.has("due_date"),
    assignees: shown.has("assignees"),
    mandatory,
    multiple: rules?.allowMultipleAssignees ?? true,
    noAssignee: rules?.allowCreatingWithoutAssignee ?? false,
    /** Off: the assignee rule names the people, and the form only shows them. */
    choose: rules?.createAssigneesWhileRaising ?? true,
    /** Third parties by email (FR-006-20). */
    thirdParty: rules?.allowIndependentActions ?? false,
    customFields: s?.customFields ?? [],
  };
}

export type Problems = Record<string, string>;

const EMAIL = /^[^@\s]+@[^@\s]+$/;

/** Problems the form can find before sending; the service checks everything again. */
export function check(draft: Draft, source: AuditSource | null, config: ConfigurationOut | null, fields: SetupField[], timeZone: string, now: Date = new Date()): Problems {
  const f = fieldsOf(config);
  const out: Problems = {};
  if (!source && !draft.title.trim()) out.title = "Enter a title.";
  if (!source && !draft.locationId) out.locationId = "Choose a location.";
  if (f.description && f.mandatory.has("description") && !draft.description.trim()) out.description = "Enter a description.";
  if (f.dueDate) {
    if (draft.due) {
      const at = fromZoneInput(draft.due, timeZone);
      if (!at || new Date(at) <= now) out.due = "Choose a due date in the future.";
    } else if (f.mandatory.has("due_date")) {
      out.due = "Choose a due date.";
    }
  }
  if (f.assignees && f.choose) {
    if (draft.assignees.some((p) => p.email) && !f.thirdParty) {
      out.assignees = "This action type does not allow people outside GetAudits.";
    } else if (!draft.assignees.length && (f.mandatory.has("assignees") || !f.noAssignee)) {
      out.assignees = "Choose who will do it.";
    } else if (!f.multiple && draft.assignees.length > 1) {
      out.assignees = "This action type takes one assignee.";
    }
  }
  for (const field of fields) {
    const v = draft.custom[field.id];
    const empty = v === undefined || v === "" || (Array.isArray(v) && !v.length);
    if (empty) {
      if (f.mandatory.has(field.id)) out[`custom.${field.id}`] = "Fill this in.";
      continue;
    }
    if (field.fieldType === "number" && !Number.isFinite(Number(v))) out[`custom.${field.id}`] = "Enter a number.";
    if (field.fieldType === "email" && !EMAIL.test(String(v))) out[`custom.${field.id}`] = "Enter an email address.";
  }
  return out;
}

/** The body the actions service takes (`RaiseIn`). */
export function toBody(draft: Draft, source: AuditSource | null, config: ConfigurationOut | null, fields: SetupField[], timeZone: string): RaiseIn {
  const f = fieldsOf(config);
  const custom: Record<string, unknown> = {};
  for (const field of fields) {
    const v = draft.custom[field.id];
    if (v === undefined || v === "" || (Array.isArray(v) && !v.length)) continue;
    custom[field.id] = field.fieldType === "number" ? Number(v) : v;
  }
  const body: RaiseIn = {
    source: source ? "audit" : "ad_hoc",
    description: draft.description.trim(),
    customFields: custom,
  };
  if (draft.title.trim()) body.title = draft.title.trim();
  if (f.priority && draft.priorityId) body.priorityId = draft.priorityId;
  if (f.dueDate && draft.due) body.dueAt = fromZoneInput(draft.due, timeZone);
  if (f.assignees && f.choose) {
    body.assignees = draft.assignees.map((p) =>
      p.userId ? { userId: p.userId, name: p.name } : { email: p.email!, name: p.name },
    );
  }
  if (source) {
    Object.assign(body, {
      auditId: source.auditId,
      questionId: source.questionId,
      questionText: source.questionText,
      locationId: source.locationId,
      checklistId: source.checklistId,
      checklistName: source.checklistName,
      versionId: source.versionId,
      departmentIds: source.departmentIds,
      reportNo: source.reportNo,
      auditDate: source.auditDate,
    });
  } else {
    body.locationId = draft.locationId;
  }
  return body;
}

/** The people an assignee rule names, as the form keeps them (FR-006-24). */
export function fromRule(rule: RuleOut | null): Person[] {
  return (rule?.assignees ?? []).map((a) => (a.userId ? { userId: a.userId, name: a.name } : { email: a.email ?? "", name: a.name }));
}

/** Server field names of `missing_fields` to the form's keys. */
export function missingToProblems(missing: string[]): Problems {
  const out: Problems = {};
  for (const m of missing) {
    if (m === "description") out.description = "Enter a description.";
    else if (m === "due_date") out.due = "Choose a due date.";
    else if (m === "assignees") out.assignees = "Choose who will do it.";
    else out[`custom.${m}`] = "Fill this in.";
  }
  return out;
}
