import { useCan, useHost } from "@getaudits/host-contract";
import { Button, Dialog, FormErrors, TagField, TextArea, TextField } from "@getaudits/ui-kit";
import { useAddInPlace } from "@getaudits/ui-parts/add";
import { useId, useState, type FormEvent } from "react";
import { problemOf } from "../api/errors";
import type { Lookups, Named } from "../shared/useLookups";
import type { ChecklistIn, ChecklistOut } from "./checklistsApi";

type Props = {
  checklist?: ChecklistOut;
  lookups: Lookups;
  submitLabel: string;
  /** Dialog title when not editing; "New checklist" when not given. */
  title?: string;
  /** Starting name for a new checklist, for example a template's name (FR-008-12). */
  initialName?: string;
  onClose: () => void;
  onSave: (body: ChecklistIn) => Promise<void>;
};

function labelsOf(ids: string[], label: (id: string) => string): string[] {
  return ids.map(label);
}

function idsOf(labels: string[], options: Named[]): string[] {
  const byLabel = new Map(options.map((o) => [o.label.toLowerCase(), o.id]));
  return labels.map((l) => byLabel.get(l.toLowerCase())).filter((id): id is string => Boolean(id));
}

/** Checklist details: name, description, tags and departments (FR-003-03). */
export function ChecklistDetailsDialog({ checklist, lookups, submitLabel, title, initialName, onClose, onSave }: Props) {
  const formId = `checklist-form-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [name, setName] = useState(checklist?.name ?? initialName ?? "");
  const [description, setDescription] = useState(checklist?.description ?? "");
  // Unknown ids (an archived tag or department) are kept as they are; only names are shown.
  const knownTags = new Set(lookups.tags.map((t) => t.id));
  const knownDepts = new Set(lookups.departments.map((d) => d.id));
  const keptTags = (checklist?.tagIds ?? []).filter((id) => !knownTags.has(id));
  const keptDepts = (checklist?.departmentIds ?? []).filter((id) => !knownDepts.has(id));
  const [tags, setTags] = useState(labelsOf((checklist?.tagIds ?? []).filter((id) => knownTags.has(id)), lookups.tagLabel));
  const [departments, setDepartments] = useState(
    labelsOf((checklist?.departmentIds ?? []).filter((id) => knownDepts.has(id)), lookups.departmentLabel),
  );
  // Departments added from here, usable before the names are read again.
  const [added, setAdded] = useState<Named[]>([]);
  const allDepartments = [...lookups.departments, ...added.filter((a) => !knownDepts.has(a.id))];
  const addDepartment = useAddInPlace(useHost(), {
    allowed: useCan("department:portal:create"),
    remote: "configuration",
    exposed: "AddDepartment",
    label: "Add department",
    onAdded: (item) => {
      setAdded((list) => [...list, { id: item.id, label: item.name }]);
      setDepartments((list) => [...list, item.name]);
      lookups.reload();
    },
  });
  const [nameError, setNameError] = useState<string | undefined>();
  const [errors, setErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) {
      setNameError("Enter a name");
      return;
    }
    setNameError(undefined);
    setErrors([]);
    setSaving(true);
    try {
      await onSave({
        name: name.trim(),
        description,
        tagIds: [...idsOf(tags, lookups.tags), ...keptTags],
        departmentIds: [...idsOf(departments, allDepartments), ...keptDepts],
      });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "duplicate_name" || problem.fieldErrors.name) {
        setNameError(problem.fieldErrors.name ?? problem.message);
      } else {
        setErrors([{ message: problem.message }]);
      }
      setSaving(false);
    }
  }

  const hint = lookups.error ? `Could not load the choices: ${lookups.error}` : undefined;
  return (
    <Dialog
      open
      title={checklist ? "Edit details" : (title ?? "New checklist")}
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            {submitLabel}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={errors} />
        <TextField label="Name" required maxLength={200} value={name} error={nameError} onChange={(e) => setName(e.target.value)} />
        <TextArea label="Description" maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} />
        <TagField
          label="Tags"
          hint={hint}
          options={lookups.tags.map((t) => t.label)}
          value={tags}
          onChange={setTags}
          maxTags={50 - keptTags.length}
        />
        <TagField
          label="Departments"
          hint={hint}
          options={allDepartments.map((d) => d.label)}
          value={departments}
          onChange={setDepartments}
          maxTags={50 - keptDepts.length}
        />
        {addDepartment.button}
      </form>
      {addDepartment.dialog}
    </Dialog>
  );
}
