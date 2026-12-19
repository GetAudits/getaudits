import { describe, expect, it } from "vitest";
import { ruleProblems, toRuleIn, type RuleDraft } from "../src/assignees/rulesModel";
import { checkConfiguration, newConfiguration, toConfigurationIn, withDefaultPriority } from "../src/settings/settingsModel";
import { GRACE, hex } from "./fakeActions";

describe("configuration model", () => {
  it("starts a new configuration from the service's defaults", () => {
    const d = newConfiguration();
    expect(d.scope).toBe("all");
    expect(d.settings.priorityChoices.filter((p) => p.isDefault)).toHaveLength(1);
    expect(checkConfiguration({ ...d, name: "Kitchen", actionType: "Corrective" })).toEqual({});
  });

  it("names every rule the service would refuse", () => {
    const d = newConfiguration();
    const bad = {
      ...d,
      name: " ",
      actionType: "",
      scope: "checklists" as const,
      scopeChecklistIds: [],
      settings: {
        ...d.settings,
        priorityChoices: [
          { id: "high", label: "High", color: "#c62828", dueInValue: 1, dueInUnit: "days" as const, isDefault: false },
          { id: "high", label: "high", color: "red", dueInValue: 0, dueInUnit: "days" as const, isDefault: false },
        ],
        mandatoryFields: ["unknown_field"],
        allowReopen: true,
        reopenPermissions: [],
        allowExtensionRequests: false,
        allowThirdPartyExtensions: true,
      },
    };
    const found = checkConfiguration(bad);
    expect(found.name).toMatch(/name/);
    expect(found.actionType).toMatch(/action type/);
    expect(found.scope).toMatch(/checklist/);
    expect(found.priorities).toMatch(/default/);
    expect(found.priorityRows).toMatch(/row 2/);
    expect(found.mandatoryFields).toMatch(/shown/);
    expect(found.reopen).toMatch(/who may reopen/);
    expect(found.extensions).toMatch(/extension requests/);
  });

  it("keeps exactly one default priority", () => {
    const d = newConfiguration();
    const next = withDefaultPriority(d.settings.priorityChoices, "high");
    expect(next.filter((p) => p.isDefault).map((p) => p.id)).toEqual(["high"]);
  });

  it("sends trimmed text, only the scope's own ids and the version on an edit", () => {
    const d = { ...newConfiguration(), name: " Kitchen ", actionType: " Corrective ", scope: "departments" as const, scopeDepartmentIds: [hex(31)], scopeChecklistIds: [hex(21)] };
    const body = toConfigurationIn(d, 4);
    expect(body).toMatchObject({ name: "Kitchen", actionType: "Corrective", scopeDepartmentIds: [hex(31)], scopeChecklistIds: [], version: 4 });
    expect(toConfigurationIn({ ...d, scope: "all" })).not.toHaveProperty("version");
    expect(toConfigurationIn({ ...d, scope: "all" }).scopeDepartmentIds).toEqual([]);
  });
});

describe("assignee rule model", () => {
  const base: RuleDraft = { name: "London", ruleType: "location", locationIds: [hex(11)], checklistIds: [], assignees: [{ userId: GRACE, name: "Grace Hopper" }] };

  it("accepts a complete rule and sends only the type's own lists", () => {
    expect(ruleProblems(base)).toEqual({});
    expect(toRuleIn({ ...base, checklistIds: [hex(21)] })).toEqual({ ...base, checklistIds: [] });
    expect(toRuleIn({ ...base, ruleType: "ad_hoc", checklistIds: [hex(21)] }).checklistIds).toEqual([]);
  });

  it("asks for what each type needs", () => {
    expect(ruleProblems({ ...base, name: "", assignees: [] })).toMatchObject({ name: expect.any(String), assignees: expect.any(String) });
    expect(ruleProblems({ ...base, locationIds: [] }).locations).toMatch(/location/);
    expect(ruleProblems({ ...base, ruleType: "checklist", locationIds: [] }).checklists).toMatch(/checklist/);
    const both = ruleProblems({ ...base, ruleType: "checklist_location", locationIds: [], checklistIds: [] });
    expect(both.locations && both.checklists).toBeTruthy();
  });
});
