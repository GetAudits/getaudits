import { Button, Checkbox, Dialog, FormErrors, SelectField, TagField, TextField } from "@getaudits/ui-kit";
import { useId, useState, type FormEvent } from "react";
import { problemOf } from "../api/errors";
import { FIELD_TYPES, isChoice, type CustomFieldIn, type CustomFieldOut, type FieldType } from "./customFieldsApi";

type Props = {
  field?: CustomFieldOut;
  onClose: () => void;
  onSave: (body: CustomFieldIn) => Promise<void>;
};

type Errors = Partial<Record<"fieldName" | "options" | "defaultValue", string>>;
const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

/** Create or edit a custom field (FR-002-38). The type is fixed once the field exists. */
export function CustomFieldFormDialog({ field, onClose, onSave }: Props) {
  const ids = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const formId = `custom-field-${ids}`;
  const [fieldName, setFieldName] = useState(field?.fieldName ?? "");
  const [displayName, setDisplayName] = useState(field?.displayName ?? "");
  const [fieldType, setFieldType] = useState<FieldType>((field?.fieldType as FieldType | undefined) ?? "text");
  const [options, setOptions] = useState<string[]>(field?.options ?? []);
  const initialDefault = field?.defaultValue ?? null;
  const [defaultText, setDefaultText] = useState(typeof initialDefault === "string" ? initialDefault : "");
  const [defaultList, setDefaultList] = useState<string[]>(Array.isArray(initialDefault) ? initialDefault : []);
  const [mandatory, setMandatory] = useState(field?.mandatory ?? false);
  const [showInApp, setShowInApp] = useState(field?.showInApp ?? true);
  const [errors, setErrors] = useState<Errors>({});
  const [formErrors, setFormErrors] = useState<{ message: string }[]>([]);
  const [saving, setSaving] = useState(false);

  function defaultValue(): string | string[] | null {
    if (fieldType === "multi_choice") return defaultList.filter((v) => options.includes(v));
    if (fieldType === "single_choice") return options.includes(defaultText) ? defaultText : null;
    return defaultText.trim() || null;
  }

  function check(): Errors {
    const found: Errors = {};
    if (!fieldName.trim()) found.fieldName = "Enter a field name";
    if (isChoice(fieldType) && options.length === 0) found.options = "Add at least one option";
    const value = defaultText.trim();
    if (value && fieldType === "number" && !Number.isFinite(Number(value))) found.defaultValue = "Enter a number";
    if (value && fieldType === "email" && !EMAIL.test(value)) found.defaultValue = "Enter an email address";
    return found;
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    const found = check();
    setErrors(found);
    setFormErrors([]);
    if (Object.keys(found).length) return;
    setSaving(true);
    const value = defaultValue();
    try {
      await onSave({
        fieldName: fieldName.trim(),
        displayName: displayName.trim() || null,
        fieldType,
        options: isChoice(fieldType) ? options : [],
        defaultValue: Array.isArray(value) && value.length === 0 ? null : value,
        mandatory,
        showInApp,
      });
    } catch (err) {
      const problem = problemOf(err);
      if (problem.code === "duplicate_field_name") setErrors({ fieldName: problem.message });
      else if (problem.fieldErrors.fieldName) setErrors({ fieldName: problem.fieldErrors.fieldName });
      else setFormErrors([{ message: problem.message }]);
      setSaving(false);
    }
  }

  const title = field ? `Edit ${field.fieldName}` : "Add custom field";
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
            {field ? "Save changes" : "Create field"}
          </Button>
        </>
      }
    >
      <form id={formId} onSubmit={submit} noValidate>
        <FormErrors errors={formErrors} />
        <TextField
          label="Field name"
          required
          maxLength={100}
          hint="Unique in your organization."
          value={fieldName}
          error={errors.fieldName}
          onChange={(e) => setFieldName(e.target.value)}
        />
        <TextField
          label="Display name"
          maxLength={100}
          hint="Shown to auditors. Leave blank to show the field name."
          value={displayName}
          onChange={(e) => setDisplayName(e.target.value)}
        />
        <SelectField
          label="Type"
          required
          disabled={Boolean(field)}
          hint={field ? "The type cannot change once the field exists." : undefined}
          value={fieldType}
          options={FIELD_TYPES}
          onChange={(e) => setFieldType(e.target.value as FieldType)}
        />
        {isChoice(fieldType) ? (
          <TagField label="Options" required hint="Press Enter after each option." value={options} error={errors.options} onChange={setOptions} maxTags={100} />
        ) : null}
        {fieldType === "single_choice" ? (
          <SelectField
            label="Default value"
            placeholder="No default"
            value={options.includes(defaultText) ? defaultText : ""}
            options={options.map((o) => ({ value: o, label: o }))}
            onChange={(e) => setDefaultText(e.target.value)}
          />
        ) : fieldType === "multi_choice" ? (
          <fieldset className="ga-fieldset">
            <legend>Default value</legend>
            {options.length === 0 ? <p className="ga-hint">Add options first.</p> : null}
            {options.map((o) => (
              <Checkbox
                key={o}
                label={o}
                checked={defaultList.includes(o)}
                onChange={(e) => {
                  const on = e.target.checked;
                  setDefaultList((l) => (on ? [...l, o] : l.filter((v) => v !== o)));
                }}
              />
            ))}
          </fieldset>
        ) : (
          <TextField
            label="Default value"
            type={fieldType === "number" ? "number" : fieldType === "email" ? "email" : "text"}
            value={defaultText}
            error={errors.defaultValue}
            onChange={(e) => setDefaultText(e.target.value)}
          />
        )}
        <Checkbox label="Mandatory" checked={mandatory} onChange={(e) => setMandatory(e.target.checked)} />
        <Checkbox label="Show in app" checked={showInApp} onChange={(e) => setShowInApp(e.target.checked)} />
      </form>
    </Dialog>
  );
}
