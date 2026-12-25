import { useHost } from "@getaudits/host-contract";
import { AddHere, useMore } from "@getaudits/ui-parts/add-here";
import { Button, Dialog, FormErrors, SelectField, TextField, useToast, type FormError } from "@getaudits/ui-kit";
import { useState } from "react";
import { useActionsClient } from "../api/client";
import { problemOf } from "../api/errors";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { addedLocation } from "../shared/addedLocation";
import { saveRule, type SettingPicks } from "../settings/settingsApi";
import { fromRule, needs, newRule, RULE_TYPE_LABEL, ruleProblems, toRuleIn, type RuleDraft, type RuleOut, type RuleProblems, type RuleType } from "./rulesModel";

const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export type RuleDialogProps = {
  rule: RuleOut | null;
  picks: SettingPicks;
  onClose: () => void;
  onSaved: (rule: RuleOut) => void;
};

/** Add or change an assignee rule (FR-006-24). */
export function RuleDialog({ rule, picks, onClose, onSaved }: RuleDialogProps) {
  const client = useActionsClient();
  const toast = useToast();
  const [d, setD] = useState<RuleDraft>(rule ? fromRule(rule) : newRule());
  const [problems, setProblems] = useState<RuleProblems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [outsideName, setOutsideName] = useState("");
  const [outsideEmail, setOutsideEmail] = useState("");
  const [outsideError, setOutsideError] = useState<string | undefined>();
  const host = useHost();
  const [locations, moreLocation] = useMore(picks.locations);
  const [checklists, moreChecklist] = useMore(picks.checklists ?? []);
  const need = needs(d.ruleType);
  const people = d.assignees.filter((a) => a.userId).map((a) => a.userId!);
  const outside = d.assignees.filter((a) => a.email);

  function setPeople(ids: string[]) {
    const chosen = ids.map((id) => {
      const known = d.assignees.find((a) => a.userId === id);
      return known ?? { userId: id, name: picks.people.find((p) => p.id === id)?.name ?? id };
    });
    setD({ ...d, assignees: [...chosen, ...outside] });
  }

  function addOutside() {
    const email = outsideEmail.trim().toLowerCase();
    if (!EMAIL.test(email)) return setOutsideError("Enter an email address.");
    if (d.assignees.some((a) => a.email === email)) return setOutsideError("This email is already an assignee.");
    setOutsideError(undefined);
    setD({ ...d, assignees: [...d.assignees, { email, name: outsideName.trim() || email }] });
    setOutsideName("");
    setOutsideEmail("");
  }

  async function save() {
    const found = ruleProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    try {
      const saved = await saveRule(client, toRuleIn(d), rule?.id);
      toast.show({ tone: "success", message: rule ? `${saved.name} saved` : `${saved.name} added` });
      onSaved(saved);
    } catch (err) {
      setTopError(problemOf(err).message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = [
    problems.name ? { message: problems.name, field: "rule-name" } : null,
    problems.locations ? { message: problems.locations } : null,
    problems.checklists ? { message: problems.checklists } : null,
    problems.assignees ? { message: problems.assignees } : null,
  ].filter((e): e is FormError => e !== null);

  return (
    <Dialog
      open
      size="lg"
      title={rule ? `Change ${rule.name}` : "Add assignee rule"}
      onClose={onClose}
      dismissDisabled={saving}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={() => void save()} disabled={saving}>
            {saving ? "Saving" : rule ? "Save" : "Add rule"}
          </Button>
        </>
      }
    >
      {errors.length || topError ? <FormErrors title={errors.length ? "Please check these fields" : "Could not save"} errors={topError ? [{ message: topError }, ...errors] : errors} /> : null}
      <TextField id="rule-name" label="Name" required maxLength={100} value={d.name} error={problems.name} onChange={(e) => setD({ ...d, name: e.target.value })} />
      <SelectField
        label="Type"
        value={d.ruleType}
        hint="The most specific active rule that matches the action's checklist and location applies, then the default rule."
        options={(Object.keys(RULE_TYPE_LABEL) as RuleType[]).map((t) => ({ value: t, label: RULE_TYPE_LABEL[t] }))}
        onChange={(e) => setD({ ...d, ruleType: e.target.value as RuleType })}
      />
      {need.mayLocate ? (
        <PickList
          legend={need.locations ? "Locations" : "Locations (optional)"}
          options={locations.map((l) => ({ id: l.id, label: l.code ? `${l.name} (${l.code})` : l.name, hint: l.companyName }))}
          value={d.locationIds}
          onChange={(locationIds) => setD({ ...d, locationIds })}
          error={problems.locations}
          emptyText="No active locations in your scope."
          add={
            <AddHere
              host={host}
              kind="location"
              onAdded={(item) => {
                moreLocation(addedLocation(item));
                setD((x) => ({ ...x, locationIds: [...x.locationIds, item.id] }));
              }}
            />
          }
        />
      ) : null}
      {need.checklists ? (
        picks.checklists === null ? (
          <p role="note">You cannot see checklists, so you cannot choose them here.</p>
        ) : (
          <PickList
            legend="Checklists"
            options={checklists.map((c) => ({ id: c.id, label: c.name }))}
            value={d.checklistIds}
            onChange={(checklistIds) => setD({ ...d, checklistIds })}
            error={problems.checklists}
            emptyText="No published checklists."
            add={
              <AddHere
                host={host}
                kind="checklist"
                onAdded={(item) => {
                  moreChecklist({ id: item.id, name: item.name });
                  setD((x) => ({ ...x, checklistIds: [...x.checklistIds, item.id] }));
                }}
              />
            }
          />
        )
      ) : null}
      <PickList
        legend="Assignees"
        options={picks.people.map((p) => ({ id: p.id, label: p.name, hint: p.email ?? undefined }))}
        value={people}
        onChange={setPeople}
        error={problems.assignees}
        emptyText="No active people."
      />
      <fieldset className="ga-settings-section">
        <legend>People outside GetAudits</legend>
        {outside.length ? (
          <ul>
            {outside.map((a) => (
              <li key={a.email}>
                {a.name} ({a.email}){" "}
                <Button size="sm" variant="secondary" aria-label={`Remove ${a.email}`} onClick={() => setD({ ...d, assignees: d.assignees.filter((x) => x.email !== a.email) })}>
                  Remove
                </Button>
              </li>
            ))}
          </ul>
        ) : null}
        <TextField label="Their name" maxLength={200} value={outsideName} onChange={(e) => setOutsideName(e.target.value)} />
        <TextField label="Their email" type="email" value={outsideEmail} error={outsideError} onChange={(e) => setOutsideEmail(e.target.value)} />
        <Button variant="secondary" onClick={addOutside}>
          Add by email
        </Button>
      </fieldset>
    </Dialog>
  );
}
