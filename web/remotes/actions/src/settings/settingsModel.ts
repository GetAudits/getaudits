import type { ConfigurationChange, ConfigurationIn, ConfigurationOut, PriorityChoice, Settings } from "../api/generated/actions/types.gen";

export type { ConfigurationOut, PriorityChoice, Settings };

/** Every settings value filled in, so the editor never reads an undefined option. */
export type FullSettings = Required<Settings> & {
  repeatDetectionRules: Required<NonNullable<Settings["repeatDetectionRules"]>>;
  assignmentRules: Required<NonNullable<Settings["assignmentRules"]>>;
  duplicateRules: Required<NonNullable<Settings["duplicateRules"]>>;
};

export type ConfigurationDraft = Required<Omit<ConfigurationIn, "settings">> & { settings: FullSettings };

export const SYSTEM_FIELDS = ["description", "priority", "due_date", "assignees", "location", "checklist", "question"] as const;

export const SYSTEM_FIELD_LABEL: Record<(typeof SYSTEM_FIELDS)[number], string> = {
  description: "Description",
  priority: "Priority",
  due_date: "Due date",
  assignees: "Assignees",
  location: "Location",
  checklist: "Checklist",
  question: "Question",
};

export const EVIDENCE_LABEL = { photo: "Photo", file: "PDF file", note: "Note" } as const;

export const RESOLUTION_LABEL = {
  root_cause: "Root cause",
  resolution_summary: "Resolution summary",
  corrective_action: "Corrective action",
  preventive_action: "Preventive action",
  estimated_cost: "Estimated cost",
} as const;

export const AUDIENCE_LABEL = { raiser: "The person who raised it", assignees: "Assignees", approvers: "Extension approvers" } as const;

export const SCOPE_LABEL = { all: "All checklists", departments: "Departments", checklists: "Checklists" } as const;

export const APPLY_LABEL = { manual: "Manual", on_failure: "Automatic on a failed answer" } as const;

/** The same defaults the service gives a new tenant (spec Q12). */
export function defaultSettings(): FullSettings {
  return {
    priorityChoices: [
      { id: "high", label: "High", color: "#c62828", dueInValue: 1, dueInUnit: "days", isDefault: false },
      { id: "medium", label: "Medium", color: "#ef6c00", dueInValue: 3, dueInUnit: "days", isDefault: true },
      { id: "low", label: "Low", color: "#2e7d32", dueInValue: 7, dueInUnit: "days", isDefault: false },
    ],
    usePriority: true,
    includeDueDate: true,
    systemFields: [...SYSTEM_FIELDS],
    mandatoryFields: [],
    customFields: [],
    evidenceRequirements: [],
    resolutionRequirements: ["root_cause", "resolution_summary"],
    mentionAudiences: ["assignees"],
    allowReopen: true,
    reopenPermissions: ["granted"],
    raisersMayReview: false,
    allowExtensionRequests: true,
    extensionApprovers: [],
    allowThirdPartyExtensions: false,
    repeatDetectionRules: { enabled: false, windowMode: "days", windowDays: 30, windowAudits: 3, raisePriorityOnRepeat: false },
    assignmentRules: {
      allowMultipleAssignees: true,
      allowIndependentActions: false,
      createAssigneesWhileRaising: true,
      allowCreatingWithoutAssignee: false,
    },
    duplicateRules: { modeOnExistingAction: "skip", allowVerificationByReinspection: false },
  };
}

function fullSettings(s: Settings): FullSettings {
  const d = defaultSettings();
  const given = Object.fromEntries(Object.entries(s).filter(([, v]) => v !== undefined)) as Partial<FullSettings>;
  return {
    ...d,
    ...given,
    repeatDetectionRules: { ...d.repeatDetectionRules, ...s.repeatDetectionRules },
    assignmentRules: { ...d.assignmentRules, ...s.assignmentRules },
    duplicateRules: { ...d.duplicateRules, ...s.duplicateRules },
    priorityChoices: s.priorityChoices.map((p) => ({ ...p, isDefault: p.isDefault ?? false })),
  };
}

export function newConfiguration(): ConfigurationDraft {
  return {
    name: "",
    actionType: "",
    description: "",
    applyMode: "manual",
    scope: "all",
    scopeChecklistIds: [],
    scopeDepartmentIds: [],
    settings: defaultSettings(),
  };
}

export function fromConfiguration(c: ConfigurationOut): ConfigurationDraft {
  return {
    name: c.name,
    actionType: c.actionType,
    description: c.description,
    applyMode: c.applyMode as ConfigurationDraft["applyMode"],
    scope: c.scope,
    scopeChecklistIds: [...c.scopeChecklistIds],
    scopeDepartmentIds: [...c.scopeDepartmentIds],
    settings: fullSettings(c.settings),
  };
}

export function withDefaultPriority(choices: PriorityChoice[], id: string): PriorityChoice[] {
  return choices.map((p) => ({ ...p, isDefault: p.id === id }));
}

/** A priority id from its label, unique among the others: lowercase letters, digits, - and _. */
export function priorityId(label: string, taken: string[]): string {
  const stem = label.toLowerCase().replace(/[^a-z0-9_-]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 56) || "priority";
  let id = stem;
  for (let n = 2; taken.includes(id); n += 1) id = `${stem}-${n}`;
  return id;
}

export type ConfigurationProblems = Partial<
  Record<"name" | "actionType" | "description" | "scope" | "priorities" | "priorityRows" | "mandatoryFields" | "reopen" | "extensions", string>
>;

/** The service's rules (`ConfigurationIn`, `Settings`), checked before sending. */
export function checkConfiguration(d: ConfigurationDraft): ConfigurationProblems {
  const out: ConfigurationProblems = {};
  if (!d.name.trim()) out.name = "Enter a name.";
  else if (d.name.trim().length > 100) out.name = "Use at most 100 characters for the name.";
  if (!d.actionType.trim()) out.actionType = "Enter an action type.";
  else if (d.actionType.trim().length > 100) out.actionType = "Use at most 100 characters for the action type.";
  if (d.description.length > 1000) out.description = "Use at most 1000 characters.";
  if (d.scope === "checklists" && d.scopeChecklistIds.length === 0) out.scope = "Choose at least one checklist.";
  if (d.scope === "departments" && d.scopeDepartmentIds.length === 0) out.scope = "Choose at least one department.";
  const choices = d.settings.priorityChoices;
  if (choices.length === 0) out.priorities = "Add at least one priority.";
  else if (choices.length > 10) out.priorities = "Use at most 10 priorities.";
  else if (choices.filter((p) => p.isDefault).length !== 1) out.priorities = "Choose exactly one default priority.";
  const rows: string[] = [];
  const seenIds = new Set<string>();
  const seenLabels = new Set<string>();
  choices.forEach((p, i) => {
    const label = p.label.trim();
    const problem =
      !label ? "enter a label"
      : label.length > 40 ? "use at most 40 characters"
      : seenLabels.has(label.toLowerCase()) || seenIds.has(p.id) ? "use a label no other priority has"
      : !/^#[0-9a-fA-F]{6}$/.test(p.color) ? "choose a colour"
      : !Number.isInteger(p.dueInValue) || p.dueInValue < 1 || p.dueInValue > 1000 ? "the due time is a whole number from 1 to 1000"
      : null;
    if (problem) rows.push(`row ${i + 1}: ${problem}`);
    seenIds.add(p.id);
    seenLabels.add(label.toLowerCase());
  });
  if (rows.length) out.priorityRows = `Priorities, ${rows.join("; ")}.`;
  const shown = new Set<string>([...d.settings.systemFields, ...d.settings.customFields]);
  if (d.settings.mandatoryFields.some((f) => !shown.has(f))) out.mandatoryFields = "Only shown fields can be mandatory.";
  if (d.settings.allowReopen && d.settings.reopenPermissions.length === 0) out.reopen = "Say who may reopen, or turn reopening off.";
  if (d.settings.allowThirdPartyExtensions && !d.settings.allowExtensionRequests) {
    out.extensions = "People outside GetAudits can ask only when extension requests are on.";
  }
  return out;
}

/** The body to send: trimmed text and only the chosen scope's ids; an edit names its version. */
export function toConfigurationIn(d: ConfigurationDraft): ConfigurationIn;
export function toConfigurationIn(d: ConfigurationDraft, version: number): ConfigurationChange;
export function toConfigurationIn(d: ConfigurationDraft, version?: number): ConfigurationIn | ConfigurationChange {
  const body: ConfigurationIn = {
    name: d.name.trim(),
    actionType: d.actionType.trim(),
    description: d.description.trim(),
    applyMode: d.applyMode,
    scope: d.scope,
    scopeChecklistIds: d.scope === "checklists" ? d.scopeChecklistIds : [],
    scopeDepartmentIds: d.scope === "departments" ? d.scopeDepartmentIds : [],
    settings: {
      ...d.settings,
      priorityChoices: d.settings.priorityChoices.map((p) => ({ ...p, label: p.label.trim() })),
      mandatoryFields: d.settings.mandatoryFields.filter((f) => [...d.settings.systemFields, ...d.settings.customFields].includes(f as never)),
    },
  };
  return version === undefined ? body : { ...body, version };
}
