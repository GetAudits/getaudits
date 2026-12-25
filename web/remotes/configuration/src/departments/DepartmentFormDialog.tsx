import { Button, Dialog, FormErrors, Icon, Spinner, TextField } from "@getaudits/ui-kit";
import { useEffect, useId, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { TagPicker } from "../shared/TagPicker";
import { departmentIcons, type DepartmentIn, type DepartmentOut } from "./departmentsApi";

type Props = {
  department?: DepartmentOut;
  /** Starting name for a new department, for example what was typed on another screen (024). */
  initialName?: string;
  onClose: () => void;
  onSave: (body: DepartmentIn) => Promise<void>;
};

/** Create or edit a department: name, built-in icon and catalogue tags (FR-002-31, plan A2). */
export function DepartmentFormDialog({ department, initialName, onClose, onSave }: Props) {
  const client = usePlatformClient();
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const formId = `department-form-${ids}`;
  const [name, setName] = useState(department?.name ?? initialName ?? "");
  const [icon, setIcon] = useState(department?.icon ?? "building");
  const [tags, setTags] = useState<string[]>(department?.tags ?? []);
  const [icons, setIcons] = useState<string[] | null>(null);
  const [nameError, setNameError] = useState<string | undefined>();
  const [errors, setErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    departmentIcons(client)
      .then(setIcons)
      .catch((err: unknown) => {
        setIcons([]);
        setErrors([{ message: `Icons could not be loaded: ${problemOf(err).message}` }]);
      });
  }, [client]);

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
      // The choices come from GET /departments/icons, so the key is one the server accepts.
      await onSave({ name: name.trim(), icon: icon as DepartmentIn["icon"], tags });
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

  const title = department ? `Edit ${department.name}` : "Add department";
  return (
    <Dialog
      open
      title={title}
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            {department ? "Save changes" : "Create department"}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={errors} />
        <TextField label="Name" required maxLength={120} value={name} error={nameError} onChange={(e) => setName(e.target.value)} />
        <fieldset className="ga-icon-choices">
          <legend>Icon</legend>
          {icons === null ? (
            <Spinner label="Loading icons" />
          ) : (
            icons.map((key) => (
              <label key={key} className="ga-icon-choice">
                <input
                  type="radio"
                  name={`icon-${ids}`}
                  value={key}
                  className="ga-visually-hidden"
                  checked={icon === key}
                  aria-label={key}
                  onChange={() => setIcon(key)}
                />
                <Icon name={key} size={24} />
              </label>
            ))
          )}
        </fieldset>
        <TagPicker
          label="Tags"
          value={tags}
          onChange={setTags}
          maxTags={50}
        />
      </form>
    </Dialog>
  );
}
