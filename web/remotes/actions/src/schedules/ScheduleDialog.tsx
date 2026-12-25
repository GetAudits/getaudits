import { useHost } from "@getaudits/host-contract";
import { AddHere, useMore } from "@getaudits/ui-parts/add-here";
import { addedLocation } from "../shared/addedLocation";
import { Button, Checkbox, Dialog, FormErrors, SelectField, TextField, useToast, type FormError } from "@getaudits/ui-kit";
import { useState } from "react";
import { useActionsClient } from "../api/client";
import { problemOf } from "../api/errors";
import { PickList } from "@getaudits/ui-parts/pick-list";
import { fieldOfProblem, fromSchedule, newSchedule, scheduleProblems, toScheduleIn, type ScheduleDraft, type ScheduleProblems } from "./scheduleModel";
import { FREQUENCY_LABEL, saveSchedule, today, WEEKDAYS, type ActionScheduleOut, type Frequency, type SchedulePicks } from "./schedulesApi";

export type ScheduleDialogProps = {
  schedule: ActionScheduleOut | null;
  picks: SchedulePicks;
  onClose: () => void;
  onSaved: (schedule: ActionScheduleOut) => void;
};

const FIELD_IDS: Partial<Record<keyof ScheduleProblems, string>> = {
  title: "schedule-title",
  configurationId: "schedule-configuration",
  locationId: "schedule-location",
  priorityId: "schedule-priority",
  monthDay: "schedule-month-day",
  startDate: "schedule-start",
  endDate: "schedule-end",
  leadDays: "schedule-lead",
};

/** Add or change an action schedule (FR-009-29). */
export function ScheduleDialog({ schedule, picks, onClose, onSaved }: ScheduleDialogProps) {
  const client = useActionsClient();
  const toast = useToast();
  const [d, setD] = useState<ScheduleDraft>(schedule ? fromSchedule(schedule) : newSchedule(picks, today()));
  const [problems, setProblems] = useState<ScheduleProblems>({});
  const [topError, setTopError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const host = useHost();
  const [locations, moreLocation] = useMore(picks.locations);
  const configuration = picks.configurations.find((c) => c.id === d.configurationId);
  const priorities = configuration?.priorities ?? [];
  const missingConfiguration = schedule && !configuration ? schedule.configurationName : null;

  function setConfiguration(id: string) {
    const next = picks.configurations.find((c) => c.id === id);
    const keep = next?.priorities.some((p) => p.id === d.priorityId);
    setD({ ...d, configurationId: id, priorityId: keep ? d.priorityId : (next?.priorities.find((p) => p.isDefault)?.id ?? "") });
  }

  function toggleDay(day: number, on: boolean) {
    setD({ ...d, weekdays: on ? [...d.weekdays, day] : d.weekdays.filter((w) => w !== day) });
  }

  async function save() {
    const found = scheduleProblems(d);
    setProblems(found);
    setTopError(null);
    if (Object.keys(found).length) return;
    setSaving(true);
    try {
      const saved = await saveSchedule(client, toScheduleIn(d), schedule?.id);
      toast.show({ tone: "success", message: schedule ? `${saved.title} saved` : `${saved.title} added` });
      onSaved(saved);
    } catch (err) {
      const problem = problemOf(err);
      const field = fieldOfProblem(problem.details);
      if (field) setProblems({ [field]: problem.message });
      else setTopError(problem.message);
    } finally {
      setSaving(false);
    }
  }

  const errors: FormError[] = (Object.entries(problems) as [keyof ScheduleProblems, string][]).map(([key, message]) => ({
    message,
    field: FIELD_IDS[key],
  }));

  return (
    <Dialog
      open
      size="lg"
      title={schedule ? `Change ${schedule.title}` : "Add task schedule"}
      onClose={onClose}
      dismissDisabled={saving}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button onClick={() => void save()} disabled={saving}>
            {saving ? "Saving" : schedule ? "Save" : "Add schedule"}
          </Button>
        </>
      }
    >
      {errors.length || topError ? <FormErrors title={errors.length ? "Please check these fields" : "Could not save"} errors={topError ? [{ message: topError }, ...errors] : errors} /> : null}
      <TextField id="schedule-title" label="Title" required maxLength={200} value={d.title} error={problems.title} onChange={(e) => setD({ ...d, title: e.target.value })} />
      <TextField label="Description" maxLength={4000} value={d.description} onChange={(e) => setD({ ...d, description: e.target.value })} />
      <SelectField
        id="schedule-configuration"
        label="Action configuration"
        required
        value={d.configurationId}
        error={problems.configurationId}
        hint={missingConfiguration ? `${missingConfiguration} is archived; choose an active configuration to save.` : "Each action is raised with this configuration's type and settings."}
        options={[{ value: "", label: "Choose a configuration" }, ...picks.configurations.map((c) => ({ value: c.id, label: `${c.name} (${c.actionType})` }))]}
        onChange={(e) => setConfiguration(e.target.value)}
      />
      {priorities.length ? (
        <SelectField
          id="schedule-priority"
          label="Priority"
          value={d.priorityId}
          error={problems.priorityId}
          options={[{ value: "", label: "The configuration's default" }, ...priorities.map((p) => ({ value: p.id, label: p.label }))]}
          onChange={(e) => setD({ ...d, priorityId: e.target.value })}
        />
      ) : null}
      <SelectField
        id="schedule-location"
        label="Location"
        required
        value={d.locationId}
        error={problems.locationId}
        hint="Dates follow the location's time zone."
        options={[
          { value: "", label: "Choose a location" },
          ...locations.map((l) => ({ value: l.id, label: `${l.code ? `${l.name} (${l.code})` : l.name}, ${l.companyName}` })),
        ]}
        onChange={(e) => setD({ ...d, locationId: e.target.value })}
      />
      <AddHere
        host={host}
        kind="location"
        onAdded={(item) => {
          moreLocation(addedLocation(item));
          setD((x) => ({ ...x, locationId: item.id }));
        }}
      />
      <PickList
        legend="Assignees (optional)"
        options={picks.people.map((p) => ({ id: p.id, label: p.name, hint: p.email ?? undefined }))}
        value={d.assigneeIds}
        onChange={(assigneeIds) => setD({ ...d, assigneeIds })}
        error={problems.assigneeIds}
        emptyText="No active people."
      />
      <p className="ga-field__hint">With no assignees, each action is assigned by the assignee rules.</p>
      <fieldset className="ga-settings-section">
        <legend>Repeat</legend>
        <SelectField
          label="Frequency"
          value={d.frequency}
          options={(Object.keys(FREQUENCY_LABEL) as Frequency[]).map((f) => ({ value: f, label: FREQUENCY_LABEL[f] }))}
          onChange={(e) => setD({ ...d, frequency: e.target.value as Frequency })}
        />
        {d.frequency === "weekly" ? (
          <fieldset className="ga-weekdays" aria-describedby={problems.weekdays ? "schedule-weekdays-error" : undefined}>
            <legend>Days of the week</legend>
            {WEEKDAYS.map((w) => (
              <Checkbox key={w.day} label={w.long} checked={d.weekdays.includes(w.day)} onChange={(e) => toggleDay(w.day, e.target.checked)} />
            ))}
            {problems.weekdays ? (
              <p id="schedule-weekdays-error" className="ga-field__error">
                {problems.weekdays}
              </p>
            ) : null}
          </fieldset>
        ) : null}
        {d.frequency === "monthly" ? (
          <TextField
            id="schedule-month-day"
            label="Day of the month"
            inputMode="numeric"
            value={d.monthDay}
            error={problems.monthDay}
            hint="In a shorter month, the last day is used."
            onChange={(e) => setD({ ...d, monthDay: e.target.value })}
          />
        ) : null}
        <TextField id="schedule-start" label="Start date" type="date" required value={d.startDate} error={problems.startDate} onChange={(e) => setD({ ...d, startDate: e.target.value })} />
        <TextField id="schedule-end" label="End date (optional)" type="date" value={d.endDate} error={problems.endDate} onChange={(e) => setD({ ...d, endDate: e.target.value })} />
        <TextField
          id="schedule-lead"
          label="Raise the action this many days before it is due"
          inputMode="numeric"
          value={d.leadDays}
          error={problems.leadDays}
          hint="0 raises it on the due date. Each action is due by the end of its day."
          onChange={(e) => setD({ ...d, leadDays: e.target.value })}
        />
      </fieldset>
    </Dialog>
  );
}
