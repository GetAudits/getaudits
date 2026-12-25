import { Button, Checkbox, SelectField, SettingsSection } from "@getaudits/ui-kit";
import type { ChecklistOut } from "../library/checklistsApi";
import type { Lookups } from "../shared/useLookups";
import { setKind, type Content } from "./model";

type Props = {
  content: Content;
  checklist: ChecklistOut;
  lookups: Lookups;
  editable: boolean;
  edit: (change: (c: Content) => Content) => void;
  onEditDetails: () => void;
};

/** The checklist's own settings, in a tab of their own (FR-029-10). */
export function ChecklistSettings({ content, checklist, lookups, editable, edit, onEditDetails }: Props) {
  return (
    <div className="ga-builder__checklist-settings">
        <SettingsSection title="What it is for" help="Decides which questions and reports are offered.">
          <SelectField
            label="Checklist kind"
            hint={
              content.kind === "incident"
                ? "Its audits are incidents. Mark a single choice or dropdown question as the Category before publishing. Changing back to Audit removes the roles."
                : "Changing to Incident lets questions carry incident roles."
            }
            value={content.kind === "incident" ? "incident" : "audit"}
            disabled={!editable}
            options={[
              { value: "audit", label: "Audit" },
              { value: "incident", label: "Incident" },
            ]}
            onChange={(e) => {
              const kind = e.target.value === "incident" ? "incident" : "audit";
              edit((c) => setKind(c, kind));
            }}
          />
          <SelectField
            label="Person seen"
            hint="Starting an audit asks who was seen, from the people seen at that location. It shows on the audit, the report and in analytics."
            value={content.personSeen ?? "off"}
            disabled={!editable}
            options={[
              { value: "off", label: "Do not ask" },
              { value: "optional", label: "Ask, optional" },
              { value: "required", label: "Ask, required" },
            ]}
            onChange={(e) => {
              const personSeen = e.target.value as "off" | "optional" | "required";
              edit((c) => ({ ...c, personSeen }));
            }}
          />
        </SettingsSection>
        <SettingsSection title="Scores" help="Answers carry scores and the audit shows a total.">
          <Checkbox
            label="Scoring"
            checked={content.scoring !== false}
            disabled={!editable}
            onChange={(e) => {
              const scoring = e.target.checked;
              edit((c) => ({ ...c, scoring }));
            }}
          />
        </SettingsSection>
        <SettingsSection title="Where it belongs" help="Helps people find it.">
          <dl className="ga-details">
            <dt>Description</dt>
            <dd>{checklist.description || "No description"}</dd>
            <dt>Tags</dt>
            <dd>{checklist.tagIds.length ? checklist.tagIds.map(lookups.tagLabel).join(", ") : "None"}</dd>
            <dt>Departments</dt>
            <dd>{checklist.departmentIds.length ? checklist.departmentIds.map(lookups.departmentLabel).join(", ") : "None"}</dd>
          </dl>
          {editable && (
            <Button size="sm" onClick={onEditDetails}>
              Edit details
            </Button>
          )}
        </SettingsSection>
    </div>
  );
}
