import type { AddDialogProps } from "@getaudits/ui-parts/add";
import { Button, Dialog, FormErrors, TextField } from "@getaudits/ui-kit";
import { useId, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { createType } from "../hierarchy/hierarchyApi";

/** Add a hierarchy type, such as Region, while adding a node (024). */
export default function AddType({ onClose, onAdded }: AddDialogProps) {
  const client = usePlatformClient();
  const formId = `add-type-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [name, setName] = useState("");
  const [nameError, setNameError] = useState<string | undefined>();
  const [formErrors, setFormErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setFormErrors([]);
    setNameError(name.trim() ? undefined : "Enter a name");
    if (!name.trim()) return;
    setSaving(true);
    try {
      const made = await createType(client, { name: name.trim(), isAnalyticsSpine: false });
      onAdded({ id: made.id, name: made.name });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "duplicate_name") setNameError(problem.message);
      else setFormErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  return (
    <Dialog
      open
      title="Add hierarchy type"
      description="A level of your organisation, for example Region or Area."
      onClose={onClose}
      dismissDisabled={saving}
      size="md"
      footer={
        <>
          <Button onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button variant="primary" type="submit" form={formId} disabled={saving}>
            Create type
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={(e) => void submit(e)} noValidate>
        <FormErrors errors={formErrors} />
        <TextField label="Name" required maxLength={120} value={name} error={nameError} onChange={(e) => setName(e.target.value)} />
      </form>
    </Dialog>
  );
}
