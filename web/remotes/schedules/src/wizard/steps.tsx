import { Checkbox, SelectField, SettingsSection, TextArea, TextField } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import type { Resolved } from "../api/generated/schedules/types.gen";
import { PickGroup, resolvedText } from "./PickGroup";
import {
  LEAD_TIMES,
  MONTHS,
  ORDINALS,
  WEEKDAYS,
  windowEnd,
  type Draft,
  type Kind,
  type Lists,
} from "./wizardModel";

export type StepProps = {
  draft: Draft;
  set: (patch: Partial<Draft>) => void;
  errors: Record<string, string>;
};

const num = (value: string) => (value === "" ? Number.NaN : Number(value));

function Radios<T extends string>({
  legend,
  name,
  value,
  options,
  onChange,
}: {
  legend: string;
  name: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <fieldset className="ga-schedules-picks">
      <legend className="ga-field__label">{legend}</legend>
      {options.map((o) => (
        <label key={o.value} className="ga-schedules-radio">
          <input type="radio" name={name} checked={value === o.value} onChange={() => onChange(o.value)} /> {o.label}
        </label>
      ))}
    </fieldset>
  );
}

export function DetailsStep({
  draft,
  set,
  errors,
  lists,
  resolved,
  companies,
  departmentName,
  addLocation,
  addChecklist,
}: StepProps & {
  lists: Lists;
  resolved: Resolved;
  companies: { id: string; name: string }[];
  departmentName: (id: string) => string;
  /** Buttons that add a missing choice; null without the right to (024). */
  addLocation?: ReactNode;
  addChecklist?: ReactNode;
}) {
  const departments = [...new Set(lists.checklists.flatMap((c) => c.departmentIds))].map((id) => ({
    id,
    label: departmentName(id),
  }));
  return (
    <>
      <SettingsSection title="Name">
      <SelectField
        label="Company"
        required
        value={draft.companyId}
        options={companies.map((c) => ({ value: c.id, label: c.name }))}
        error={errors.company}
        onChange={(e) => {
          const company = companies.find((c) => c.id === e.target.value);
          if (company) set({ companyId: company.id, companyName: company.name, locationIds: [], locationTagIds: [] });
        }}
      />
      <TextField
        label="Title"
        hint="Leave empty to use the suggested title, shown on the review step."
        value={draft.title}
        maxLength={200}
        error={errors.title}
        onChange={(e) => set({ title: e.target.value, titleEdited: e.target.value.trim() !== "" })}
      />
      <TextField
        label="Category"
        value={draft.category}
        maxLength={100}
        error={errors.category}
        onChange={(e) => set({ category: e.target.value })}
      />
      <TextArea
        label="Description"
        value={draft.description}
        maxLength={2000}
        onChange={(e) => set({ description: e.target.value })}
      />
      </SettingsSection>
      <SettingsSection title="Where" help="Pick places, or a tag to include every place that has it.">
        <PickGroup
          legend="Location tags"
          options={lists.locationTags}
          selected={draft.locationTagIds}
          onChange={(ids) => set({ locationTagIds: ids })}
          empty="No location of this company carries a tag."
        />
        <PickGroup
          legend="Locations"
          options={lists.locations.map((l) => ({ id: l.id, label: l.name }))}
          selected={draft.locationIds}
          onChange={(ids) => set({ locationIds: ids })}
          empty={`No active location of this company is in your access.${addLocation ? "" : " Ask an administrator to add one."}`}
          action={addLocation}
          error={errors.locations}
        />
        <p className="ga-field__hint">
          {resolvedText(resolved.locations?.length ?? 0, "location", "locations", (resolved.locations ?? []).map((l) => l.name))}
        </p>
      </SettingsSection>
      <SettingsSection title="What" help="Pick checklists, or a department to include all of its checklists.">
        <PickGroup
          legend="Departments"
          options={departments}
          selected={draft.departmentIds}
          onChange={(ids) => set({ departmentIds: ids })}
          empty="No published checklist belongs to a department."
        />
        <PickGroup
          legend="Checklists"
          options={lists.checklists.map((c) => ({ id: c.id, label: c.name }))}
          selected={draft.checklistIds}
          onChange={(ids) => set({ checklistIds: ids })}
          empty={`No published checklist is in your access.${addChecklist ? "" : " Ask an administrator to add one."}`}
          action={addChecklist}
          error={errors.checklists}
        />
        <p className="ga-field__hint">
          {resolvedText(resolved.checklists?.length ?? 0, "checklist", "checklists", (resolved.checklists ?? []).map((c) => c.name))}
        </p>
      </SettingsSection>
      <SettingsSection title="Who">
        <PickGroup
          legend="User tags"
          options={lists.userTags}
          selected={draft.userTagIds}
          onChange={(ids) => set({ userTagIds: ids })}
          empty="No person you may assign carries a tag."
        />
        <PickGroup
          legend="People"
          options={lists.people.map((p) => ({ id: p.id, label: p.name }))}
          selected={draft.userIds}
          onChange={(ids) => set({ userIds: ids })}
          empty="Nobody can be assigned."
          error={errors.assignees}
        />
        <p className="ga-field__hint">
          {resolvedText(resolved.assignees?.length ?? 0, "person", "people", (resolved.assignees ?? []).map((p) => p.name))}
        </p>
        <Radios
          legend="Assignee mode"
          name="assignee-mode"
          value={draft.assigneeMode}
          options={[
            { value: "any", label: "Any assignee: one occurrence per location and checklist" },
            { value: "each", label: "Each assignee: one occurrence per person" },
          ]}
          onChange={(v) => set({ assigneeMode: v })}
        />
        <Checkbox
          label="Only create for users responsible for each location"
          hint="An assignee is used at a location only when it is one of their responsible locations."
          checked={draft.responsibleOnly}
          onChange={(e) => set({ responsibleOnly: e.target.checked })}
        />
      </SettingsSection>
    </>
  );
}

const KINDS: { value: Kind; label: string }[] = [
  { value: "once", label: "Once" },
  { value: "daily", label: "Daily" },
  { value: "weekly", label: "Weekly" },
  { value: "monthly", label: "Monthly" },
  { value: "yearly", label: "Yearly" },
];
const UNIT: Record<Kind, string> = { once: "", daily: "days", weekly: "weeks", monthly: "months", yearly: "years" };

export function ConfigurationStep({ draft, set, errors }: StepProps) {
  const repeats = draft.kind !== "once";
  return (
    <>
      <SettingsSection title="How often">
      <SelectField
        label="Frequency"
        required
        value={draft.kind}
        options={KINDS}
        onChange={(e) => set({ kind: e.target.value as Kind })}
      />
      {repeats ? (
        <TextField
          label={`Repeat every (${UNIT[draft.kind]})`}
          type="number"
          min={1}
          max={99}
          value={Number.isNaN(draft.interval) ? "" : String(draft.interval)}
          error={errors.interval}
          onChange={(e) => set({ interval: num(e.target.value) })}
        />
      ) : null}
      {draft.kind === "weekly" ? (
        <PickGroup
          legend="On"
          options={WEEKDAYS.map((label, i) => ({ id: String(i), label }))}
          selected={draft.weekdays.map(String)}
          onChange={(ids) => set({ weekdays: ids.map(Number) })}
          empty=""
          error={errors.weekdays}
        />
      ) : null}
      {draft.kind === "monthly" ? (
        <Radios
          legend="Monthly on"
          name="month-mode"
          value={draft.monthMode}
          options={[
            { value: "day", label: "A day of the month" },
            { value: "nth", label: "A weekday of the month" },
          ]}
          onChange={(v) => set({ monthMode: v })}
        />
      ) : null}
      {draft.kind === "yearly" ? (
        <SelectField
          label="Month"
          value={String(draft.month)}
          options={MONTHS.map((label, i) => ({ value: String(i + 1), label }))}
          onChange={(e) => set({ month: Number(e.target.value) })}
        />
      ) : null}
      {(draft.kind === "monthly" && draft.monthMode === "day") || draft.kind === "yearly" ? (
        <TextField
          label="Day of the month"
          hint="In shorter months, a day past the end falls on the last day."
          type="number"
          min={1}
          max={31}
          value={Number.isNaN(draft.monthDay) ? "" : String(draft.monthDay)}
          error={errors.monthDay}
          onChange={(e) => set({ monthDay: num(e.target.value) })}
        />
      ) : null}
      {draft.kind === "monthly" && draft.monthMode === "nth" ? (
        <>
          <SelectField
            label="Which"
            value={String(draft.nth)}
            options={ORDINALS.map((o) => ({ value: String(o.value), label: o.label }))}
            onChange={(e) => set({ nth: Number(e.target.value) })}
          />
          <SelectField
            label="Weekday"
            value={String(draft.weekday)}
            options={WEEKDAYS.map((label, i) => ({ value: String(i), label }))}
            onChange={(e) => set({ weekday: Number(e.target.value) })}
          />
        </>
      ) : null}
      <TextField
        label={repeats ? "Start date" : "Date"}
        type="date"
        required
        value={draft.start}
        error={errors.start}
        onChange={(e) => set({ start: e.target.value })}
      />
      {repeats ? (
        <>
          <Radios
            legend="Ends"
            name="ends"
            value={draft.end}
            options={[
              { value: "never", label: "Never" },
              { value: "until", label: "On a date" },
              { value: "count", label: "After a number of dates" },
            ]}
            onChange={(v) => set({ end: v })}
          />
          {draft.end === "until" ? (
            <TextField
              label="End date"
              type="date"
              value={draft.until}
              min={draft.start}
              error={errors.until}
              onChange={(e) => set({ until: e.target.value })}
            />
          ) : null}
          {draft.end === "count" ? (
            <TextField
              label="Number of dates"
              type="number"
              min={1}
              max={999}
              value={Number.isNaN(draft.count) ? "" : String(draft.count)}
              error={errors.count}
              onChange={(e) => set({ count: num(e.target.value) })}
            />
          ) : null}
        </>
      ) : null}
      </SettingsSection>
      <SettingsSection title="Time of day" help="Local time at each location.">
      <TextField
        label="Start time"
        hint="24-hour clock, HH:MM."
        required
        inputMode="numeric"
        value={draft.startTime}
        error={errors.startTime}
        onChange={(e) => set({ startTime: e.target.value })}
      />
      <TextField
        label="Duration (minutes)"
        type="number"
        min={15}
        max={10080}
        required
        value={Number.isNaN(draft.durationMinutes) ? "" : String(draft.durationMinutes)}
        error={errors.duration}
        onChange={(e) => set({ durationMinutes: num(e.target.value) })}
      />
      {!errors.startTime && !errors.duration && /^\d\d:\d\d$/.test(draft.startTime) && draft.durationMinutes >= 15 ? (
        <p>Window: {draft.startTime} to {windowEnd(draft.startTime, draft.durationMinutes)}, in each location's time zone</p>
      ) : null}
      <details className="ga-schedules-wizard__help">
        <summary>How do time zones work?</summary>
        <p>
          Times are wall clock times at each location. A schedule starting at 09:00 starts at 09:00 in London for a
          London site and at 09:00 in Kolkata for a Kolkata site, including across daylight saving changes. Lists show
          each occurrence in its location's time zone.
        </p>
      </details>
      </SettingsSection>
    </>
  );
}

export function RemindersStep({ draft, set }: StepProps) {
  const leads = LEAD_TIMES.map((o) => ({ id: String(o.value), label: o.label }));
  return (
    <>
      <SettingsSection title="Reminders" help="Reminders are sent by notifications once they are switched on. Choose up to 5 of each.">
      <SelectField
        label="Due soon"
        hint="An occurrence shows as due soon this long before its window starts."
        value={String(draft.dueSoonMinutes)}
        options={LEAD_TIMES.map((o) => ({ value: String(o.value), label: `${o.label} before start` }))}
        onChange={(e) => set({ dueSoonMinutes: Number(e.target.value) })}
      />
      <PickGroup
        legend="Remind before start"
        options={leads}
        selected={draft.remindBeforeStartMinutes.map(String)}
        onChange={(ids) => set({ remindBeforeStartMinutes: ids.map(Number).slice(0, 5) })}
        empty=""
        filterFrom={99}
      />
      <PickGroup
        legend="Remind before the window ends"
        options={leads}
        selected={draft.remindBeforeEndMinutes.map(String)}
        onChange={(ids) => set({ remindBeforeEndMinutes: ids.map(Number).slice(0, 5) })}
        empty=""
        filterFrom={99}
      />
      </SettingsSection>
      <SettingsSection title="Access">
      <Checkbox
        label="Lock occurrences to their window"
        hint="A locked occurrence's audit can only start inside its window."
        checked={draft.lockDefault}
        onChange={(e) => set({ lockDefault: e.target.checked })}
      />
      <SelectField
        label="Late start"
        hint="How long after the window ends an audit may still start, before the occurrence is missed."
        value={String(draft.lateMinutes)}
        options={[{ value: "0", label: "Not allowed" }, ...LEAD_TIMES.map((o) => ({ value: String(o.value), label: `Up to ${o.label} late` }))]}
        onChange={(e) => set({ lateMinutes: Number(e.target.value) })}
      />
      </SettingsSection>
    </>
  );
}
