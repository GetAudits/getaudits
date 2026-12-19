import type { Assignee, RuleIn, RuleOut } from "../api/generated/actions/types.gen";

export type { Assignee, RuleOut };

export type RuleType = RuleIn["ruleType"];

export const RULE_TYPE_LABEL: Record<RuleType, string> = {
  location: "By location",
  checklist: "By checklist",
  checklist_location: "By checklist and location",
  ad_hoc: "Ad hoc",
};

export type RuleDraft = { name: string; ruleType: RuleType; locationIds: string[]; checklistIds: string[]; assignees: Assignee[] };

export function needs(type: RuleType): { locations: boolean; checklists: boolean; mayLocate: boolean } {
  return {
    locations: type === "location" || type === "checklist_location",
    checklists: type === "checklist" || type === "checklist_location",
    // An ad hoc rule may name locations, never checklists.
    mayLocate: type !== "checklist",
  };
}

export function newRule(): RuleDraft {
  return { name: "", ruleType: "location", locationIds: [], checklistIds: [], assignees: [] };
}

export function fromRule(r: RuleOut): RuleDraft {
  return { name: r.name, ruleType: r.ruleType, locationIds: [...r.locationIds], checklistIds: [...r.checklistIds], assignees: r.assignees.map((a) => ({ ...a })) };
}

export type RuleProblems = Partial<Record<"name" | "locations" | "checklists" | "assignees", string>>;

/** The service's rules (`RuleIn`), checked before sending. */
export function ruleProblems(d: RuleDraft): RuleProblems {
  const out: RuleProblems = {};
  const need = needs(d.ruleType);
  if (!d.name.trim()) out.name = "Enter a name.";
  else if (d.name.trim().length > 100) out.name = "Use at most 100 characters.";
  if (need.locations && d.locationIds.length === 0) out.locations = "Choose at least one location.";
  if (need.checklists && d.checklistIds.length === 0) out.checklists = "Choose at least one checklist.";
  if (d.assignees.length === 0) out.assignees = "Add at least one assignee.";
  else if (d.assignees.length > 50) out.assignees = "Use at most 50 assignees.";
  return out;
}

/** The body to send: only the lists the rule type uses. */
export function toRuleIn(d: RuleDraft): RuleIn {
  const need = needs(d.ruleType);
  return {
    name: d.name.trim(),
    ruleType: d.ruleType,
    locationIds: need.mayLocate ? d.locationIds : [],
    checklistIds: need.checklists ? d.checklistIds : [],
    assignees: d.assignees,
  };
}
