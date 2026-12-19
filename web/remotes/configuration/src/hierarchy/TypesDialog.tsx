import { Button, Checkbox, Dialog, FormErrors, TextField } from "@getaudits/ui-kit";
import { useId, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { problemOf } from "../api/errors";
import { createType, updateType, type HierarchyTypeOut } from "./hierarchyApi";

type Props = {
  types: HierarchyTypeOut[];
  canCreate: boolean;
  canEdit: boolean;
  onClose: () => void;
  onChanged: () => void;
};

/** Hierarchy types (levels such as region and area); one of them is the analytics spine (A14). */
export function TypesDialog({ types, canCreate, canEdit, onClose, onChanged }: Props) {
  const client = usePlatformClient();
  const formId = `types-form-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [name, setName] = useState("");
  const [spine, setSpine] = useState(false);
  const [error, setError] = useState<string | undefined>();
  const [formErrors, setFormErrors] = useState<{ message: string }[]>([]);
  const [busy, setBusy] = useState(false);

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    setBusy(true);
    setFormErrors([]);
    try {
      await action();
      onChanged();
      return true;
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "duplicate_name") setError(problem.message);
      else setFormErrors([{ message: problem.message }]);
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function add(e: FormEvent) {
    e.preventDefault();
    if (!name.trim()) {
      setError("Enter a name");
      return;
    }
    setError(undefined);
    if (await run(() => createType(client, { name: name.trim(), isAnalyticsSpine: spine }))) {
      setName("");
      setSpine(false);
    }
  }

  return (
    <Dialog open title="Hierarchy types" onClose={onClose} dismissDisabled={busy} size="md" footer={<Button onClick={onClose}>Close</Button>}>
      <FormErrors errors={formErrors} />
      <ul className="ga-card__list">
        {types.map((t) => (
          <li key={t.id} className="ga-card__item">
            <span>{t.name}</span>
            {t.isAnalyticsSpine ? (
              <span className="ga-tag">Analytics spine</span>
            ) : canEdit ? (
              <Button
                size="sm"
                aria-label={`Make ${t.name} the analytics spine`}
                disabled={busy}
                onClick={() => void run(() => updateType(client, t.id, { name: t.name, isAnalyticsSpine: true }))}
              >
                Make analytics spine
              </Button>
            ) : null}
          </li>
        ))}
      </ul>
      {canCreate ? (
        <form id={formId} onSubmit={add} noValidate>
          <TextField label="New type name" maxLength={120} value={name} error={error} onChange={(e) => setName(e.target.value)} />
          <Checkbox label="Make it the analytics spine" checked={spine} onChange={(e) => setSpine(e.target.checked)} />
          <Button type="submit" variant="primary" disabled={busy}>
            Add type
          </Button>
        </form>
      ) : null}
    </Dialog>
  );
}
