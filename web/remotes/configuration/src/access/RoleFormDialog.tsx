import {
  Button,
  Checkbox,
  ConfirmDialog,
  Dialog,
  FormErrors,
  Spinner,
  TextArea,
  TextField,
  type FormError,
} from "@getaudits/ui-kit";
import { useEffect, useId, useState, type FormEvent } from "react";
import { usePlatformClient } from "../api/client";
import { isAbort, problemOf } from "../api/errors";
import { TIER_LABEL } from "../users/usersApi";
import { activePolicies, type PolicyOut, type RoleIn, type RoleOut } from "./accessApi";

type TierChange = { newTier: string; users: { id: string; name: string }[] };

export type RoleFormDialogProps = {
  /** The role to edit; omit to create one. */
  role?: RoleOut;
  onClose: () => void;
  /** Saves the role; `confirm` is true only after the user accepted a licence change. */
  onSave: (body: RoleIn, confirm: boolean) => Promise<void>;
};

/**
 * Create or edit a role from permission sets (FR-002-16 to 19). The role's licence is the highest
 * of its sets; when that change would take the role from people, the server lists them and the
 * change is applied only after the user confirms.
 */
export function RoleFormDialog({ role, onClose, onSave }: RoleFormDialogProps) {
  const client = usePlatformClient();
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const [name, setName] = useState(role?.name ?? "");
  const [description, setDescription] = useState(role?.description ?? "");
  const [chosen, setChosen] = useState<string[]>(role?.policies.map((p) => p.id) ?? []);
  const [policies, setPolicies] = useState<PolicyOut[] | null>(null);
  const [errors, setErrors] = useState<FormError[]>([]);
  const [saving, setSaving] = useState(false);
  const [tierChange, setTierChange] = useState<TierChange | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    activePolicies(client, controller.signal).then(
      (items) => setPolicies(items.filter((p) => p.name !== "Owner" || !p.isSystem)),
      (err: unknown) => {
        if (!isAbort(err)) setErrors([{ message: problemOf(err).message }]);
      },
    );
    return () => controller.abort();
  }, [client]);

  const nameId = `role-name-${ids}`;
  const body = (): RoleIn => ({ name: name.trim(), description: description.trim() || null, policyIds: chosen });

  async function save(confirm: boolean): Promise<void> {
    setSaving(true);
    try {
      await onSave(body(), confirm);
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "tier_change" && !confirm) setTierChange(problem.details as TierChange);
      else setErrors([{ message: problem.message }]);
      setTierChange((current) => (confirm ? null : current));
    } finally {
      setSaving(false);
    }
  }

  function submit(e: FormEvent): void {
    e.preventDefault();
    const found: FormError[] = [];
    if (!name.trim()) found.push({ message: "Enter a name.", field: nameId });
    if (chosen.length === 0) found.push({ message: "Choose at least one permission set." });
    setErrors(found);
    if (found.length === 0) void save(false);
  }

  const title = role ? `Edit ${role.name}` : "Add role";
  const formId = `role-form-${ids}`;
  return (
    <>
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
              {role ? "Save changes" : "Create role"}
            </Button>
          </>
        }
      >
        <form id={formId} onSubmit={submit} noValidate>
          <FormErrors errors={errors} />
          <TextField id={nameId} label="Name" required maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
          <TextArea label="Description" maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
          <fieldset className="ga-fieldset">
            <legend>Permission sets</legend>
            <p className="ga-hint">The role's licence is the highest licence among its sets.</p>
            {policies === null ? (
              <Spinner label="Loading permission sets" />
            ) : (
              policies.map((p) => (
                <Checkbox
                  key={p.id}
                  label={`${p.name} (${TIER_LABEL[p.licenceType] ?? p.licenceType})`}
                  checked={chosen.includes(p.id)}
                  onChange={(e) => {
                    const on = e.target.checked;
                    setChosen((c) => (on ? [...c, p.id] : c.filter((id) => id !== p.id)));
                  }
                  }
                />
              ))
            )}
          </fieldset>
        </form>
      </Dialog>
      <ConfirmDialog
        open={tierChange !== null}
        title="Change the role's licence?"
        message={
          tierChange ? (
            <>
              <p>
                The role becomes {TIER_LABEL[tierChange.newTier] ?? tierChange.newTier}. These people hold a different
                licence and will lose the role:
              </p>
              <ul>
                {tierChange.users.map((u) => (
                  <li key={u.id}>{u.name}</li>
                ))}
              </ul>
            </>
          ) : (
            ""
          )
        }
        confirmLabel="Change licence"
        busy={saving}
        onCancel={() => setTierChange(null)}
        onConfirm={() => void save(true)}
      />
    </>
  );
}
