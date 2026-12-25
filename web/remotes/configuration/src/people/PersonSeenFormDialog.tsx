import { Button, Dialog, FormErrors, TextField } from "@getaudits/ui-kit";
import { useCallback, useId, useState, type FormEvent } from "react";
import { problemOf } from "../api/errors";
import { LocationPicker } from "../access/DataPickers";
import type { PersonSeenIn, PersonSeenOut } from "./peopleApi";

type Props = {
  person?: PersonSeenOut;
  /** Locations a new person starts with (024). */
  startLocationIds?: string[];
  onClose: () => void;
  onSave: (body: PersonSeenIn) => Promise<void>;
};

/** Add or edit a person seen: name, optional reference and role, locations (FR-009-25). */
export function PersonSeenFormDialog({ person, startLocationIds, onClose, onSave }: Props) {
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const formId = `person-form-${ids}`;
  const [name, setName] = useState(person?.name ?? "");
  const [reference, setReference] = useState(person?.reference ?? "");
  const [role, setRole] = useState(person?.role ?? "");
  const [locationIds, setLocationIds] = useState<string[]>(person?.locationIds ?? startLocationIds ?? []);
  const [nameError, setNameError] = useState<string | undefined>();
  const [errors, setErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);
  const ignoreNames = useCallback(() => undefined, []);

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
      await onSave({ name: name.trim(), reference: reference.trim(), role: role.trim(), locationIds });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.fieldErrors.name) setNameError(problem.fieldErrors.name);
      else setErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title={person ? `Edit ${person.name}` : "Add person seen"}
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            {person ? "Save changes" : "Add person"}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={errors} />
        <TextField label="Name" required maxLength={100} value={name} error={nameError} onChange={(e) => setName(e.target.value)} />
        <TextField
          label="Reference"
          hint="Optional, for example a staff or resident number."
          maxLength={50}
          value={reference}
          onChange={(e) => setReference(e.target.value)}
        />
        <TextField label="Role" hint="Optional." maxLength={100} value={role} onChange={(e) => setRole(e.target.value)} />
        <LocationPicker radioName={`locations-${ids}`} value={locationIds} onChange={setLocationIds} onNames={ignoreNames} />
      </form>
    </Dialog>
  );
}
