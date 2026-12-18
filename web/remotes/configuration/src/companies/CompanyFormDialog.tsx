import { Button, Dialog, FormErrors, TextArea, TextField, type FormError } from "@getaudits/ui-kit";
import { useId, useState, type FormEvent } from "react";
import { problemOf } from "../api/errors";
import type { CompanyIn, CompanyOut } from "./companiesApi";

/** Limits from services/platform/src/getaudits_platform/schemas/companies.py. */
export const NAME_MAX = 200;
export const DESCRIPTION_MAX = 2000;
export const CODE_PATTERN = /^[A-Za-z0-9][A-Za-z0-9_.-]{0,49}$/;
const CODE_RULE = "Use letters, digits, dot, dash or underscore, up to 50 characters, starting with a letter or digit.";

type Field = "name" | "code" | "description";
type Values = Record<Field, string>;

export type CompanyFormDialogProps = {
  /** The company to edit; omit to create one. */
  company?: CompanyOut;
  onClose: () => void;
  /** Sends the form; throw ApiFailure to show the server's reason in the dialog. */
  onSubmit: (body: CompanyIn) => Promise<void>;
};

function check(values: Values): Partial<Record<Field, string>> {
  const errors: Partial<Record<Field, string>> = {};
  const name = values.name.trim();
  const code = values.code.trim();
  if (!name) errors.name = "Enter a name.";
  else if (name.length > NAME_MAX) errors.name = `Use at most ${NAME_MAX} characters.`;
  if (code && !CODE_PATTERN.test(code)) errors.code = CODE_RULE;
  if (values.description.length > DESCRIPTION_MAX) errors.description = `Use at most ${DESCRIPTION_MAX} characters.`;
  return errors;
}

/** Create or edit a company. The server checks every rule again. */
export function CompanyFormDialog({ company, onClose, onSubmit }: CompanyFormDialogProps) {
  const editing = company !== undefined;
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const fieldId = (f: Field) => `company-${f}-${ids}`;
  const [values, setValues] = useState<Values>({
    name: company?.name ?? "",
    code: company?.code ?? "",
    description: company?.description ?? "",
  });
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function set(field: Field, value: string): void {
    setValues((v) => ({ ...v, [field]: value }));
  }

  async function submit(e: FormEvent<HTMLFormElement>): Promise<void> {
    e.preventDefault();
    if (busy) return;
    setFormError(null);
    const found = check(values);
    setErrors(found);
    if (Object.keys(found).length > 0) return;
    const description = values.description.trim();
    const code = values.code.trim();
    setBusy(true);
    try {
      await onSubmit({ name: values.name.trim(), code: code || null, description: description || null });
    } catch (err) {
      const p = problemOf(err);
      const fromServer: Partial<Record<Field, string>> = {};
      for (const f of ["name", "code", "description"] as const) {
        if (p.fieldErrors[f]) fromServer[f] = p.fieldErrors[f];
      }
      if (p.code === "duplicate_code") fromServer.code = p.message;
      setErrors(fromServer);
      setFormError(Object.keys(fromServer).length > 0 ? null : p.message);
      setBusy(false);
    }
  }

  const summary: FormError[] = (["name", "code", "description"] as const)
    .filter((f) => errors[f])
    .map((f) => ({ field: fieldId(f), message: errors[f]! }));
  if (formError) summary.push({ message: formError });
  const formId = `company-form-${ids}`;

  return (
    <Dialog
      open
      title={editing ? "Edit company" : "New company"}
      onClose={onClose}
      dismissDisabled={busy}
      footer={
        <>
          <Button onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button type="submit" form={formId} variant="primary" loading={busy}>
            {editing ? "Save changes" : "Create company"}
          </Button>
        </>
      }
    >
      <form id={formId} noValidate onSubmit={(e) => void submit(e)}>
        <FormErrors errors={summary} />
        <TextField
          id={fieldId("name")}
          label="Name"
          required
          maxLength={NAME_MAX}
          value={values.name}
          error={errors.name}
          onChange={(e) => set("name", e.target.value)}
        />
        <TextField
          id={fieldId("code")}
          label="Code"
          hint={editing ? "Leave as is to keep the current code." : "Leave blank to have one generated."}
          maxLength={50}
          value={values.code}
          error={errors.code}
          onChange={(e) => set("code", e.target.value)}
        />
        <TextArea
          id={fieldId("description")}
          label="Description"
          rows={3}
          maxLength={DESCRIPTION_MAX}
          value={values.description}
          error={errors.description}
          onChange={(e) => set("description", e.target.value)}
        />
      </form>
    </Dialog>
  );
}
