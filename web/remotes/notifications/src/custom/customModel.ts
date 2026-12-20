import type { CustomIn, CustomOut } from "../api/generated/notifications/types.gen";
import { recipientDraft, recipientProblem, toRecipients, type RecipientDraft } from "../shared/RecipientsField";
import type { Channel } from "../shared/labels";

export type Feature = CustomIn["feature"];
export type TriggerType = CustomIn["trigger"]["type"];

export const TRIGGERS: Record<Feature, { type: TriggerType; label: string }[]> = {
  audits: [
    { type: "score_below", label: "Audit submitted with a score below a value" },
    { type: "failed_question", label: "Audit with a failed answer on chosen questions" },
  ],
  actions: [{ type: "overdue_days", label: "Action overdue by more than a number of days" }],
};

export const TRIGGER_LABEL: Record<string, string> = Object.fromEntries(
  Object.values(TRIGGERS)
    .flat()
    .map((t) => [t.type, t.label]),
);

export type CustomDraft = {
  name: string;
  feature: Feature;
  trigger: TriggerType;
  value: string;
  days: string;
  questionIds: string[];
  companyIds: string[];
  locationIds: string[];
  checklistIds: string[];
  departmentIds: string[];
  recipients: RecipientDraft;
  channels: Channel[];
  enabled: boolean;
  escalate: boolean;
  afterHours: string;
  escalation: RecipientDraft;
};

export function newCustom(): CustomDraft {
  return {
    name: "",
    feature: "audits",
    trigger: "score_below",
    value: "",
    days: "",
    questionIds: [],
    companyIds: [],
    locationIds: [],
    checklistIds: [],
    departmentIds: [],
    recipients: recipientDraft(),
    channels: ["in_app", "email"],
    enabled: true,
    escalate: false,
    afterHours: "24",
    escalation: recipientDraft(),
  };
}

export function fromCustom(c: CustomOut): CustomDraft {
  return {
    name: c.name,
    feature: c.feature as Feature,
    trigger: c.trigger.type as TriggerType,
    value: c.trigger.value == null ? "" : String(c.trigger.value),
    days: c.trigger.days == null ? "" : String(c.trigger.days),
    questionIds: [...(c.trigger.questionIds ?? [])],
    companyIds: [...(c.scope.companyIds ?? [])],
    locationIds: [...(c.scope.locationIds ?? [])],
    checklistIds: [...(c.scope.checklistIds ?? [])],
    departmentIds: [...(c.scope.departmentIds ?? [])],
    recipients: recipientDraft(c.recipients),
    channels: c.channels as Channel[],
    enabled: c.enabled,
    escalate: c.escalation !== null,
    afterHours: String(c.escalation?.afterHours ?? 24),
    escalation: recipientDraft(c.escalation?.recipients),
  };
}

export type CustomProblems = Partial<Record<"name" | "value" | "days" | "questions" | "recipients" | "channels" | "afterHours" | "escalation", string>>;

const whole = (s: string) => /^\d+$/.test(s.trim());

/** The service's rules (`CustomIn` and its checks), before sending. */
export function customProblems(d: CustomDraft): CustomProblems {
  const out: CustomProblems = {};
  if (!d.name.trim()) out.name = "Enter a name.";
  else if (d.name.trim().length > 120) out.name = "Use at most 120 characters.";
  if (d.trigger === "score_below") {
    const v = Number(d.value);
    if (d.value.trim() === "" || Number.isNaN(v) || v < 0 || v > 100) out.value = "Enter a score from 0 to 100.";
  }
  if (d.trigger === "failed_question" && d.questionIds.length === 0) out.questions = "Choose at least one question.";
  if (d.trigger === "overdue_days" && (!whole(d.days) || Number(d.days) < 1 || Number(d.days) > 365)) out.days = "Enter a whole number of days from 1 to 365.";
  const r = recipientProblem(d.recipients, false);
  if (r) out.recipients = r;
  if (d.channels.length === 0) out.channels = "Choose at least one channel.";
  if (d.feature === "actions" && d.escalate) {
    if (!whole(d.afterHours) || Number(d.afterHours) < 1 || Number(d.afterHours) > 720) out.afterHours = "Enter a whole number of hours from 1 to 720.";
    const e = recipientProblem(d.escalation, false);
    if (e) out.escalation = e;
  }
  return out;
}

export function toCustomIn(d: CustomDraft): CustomIn {
  return {
    name: d.name.trim(),
    feature: d.feature,
    trigger: {
      type: d.trigger,
      value: d.trigger === "score_below" ? Number(d.value) : null,
      days: d.trigger === "overdue_days" ? Number(d.days) : null,
      questionIds: d.trigger === "failed_question" ? d.questionIds : [],
    },
    scope: {
      companyIds: d.companyIds,
      locationIds: d.locationIds,
      checklistIds: d.checklistIds,
      departmentIds: d.feature === "audits" ? d.departmentIds : [],
    },
    recipients: toRecipients(d.recipients, false),
    channels: d.channels,
    enabled: d.enabled,
    escalation: d.feature === "actions" && d.escalate ? { afterHours: Number(d.afterHours), recipients: toRecipients(d.escalation, false) } : null,
  };
}

/** One line describing a trigger, for the list. */
export function triggerText(c: CustomOut): string {
  const t = c.trigger;
  if (t.type === "score_below") return `Score below ${t.value ?? "?"}%`;
  if (t.type === "failed_question") return `Failed answer on ${t.questionIds?.length ?? 0} ${t.questionIds?.length === 1 ? "question" : "questions"}`;
  if (t.type === "overdue_days") return `Overdue by more than ${t.days ?? "?"} days`;
  return t.type;
}
