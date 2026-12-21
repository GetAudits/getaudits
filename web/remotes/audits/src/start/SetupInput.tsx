import { Checkbox, SelectField, TextField } from "@getaudits/ui-kit";
import type { SetupField, SetupValue } from "./startModel";

/** One setup field on a start screen (FR-005-04): choice, multiple choice, number, email or text. */
export function SetupInput({
  field,
  value,
  error,
  onChange,
}: {
  field: SetupField;
  value: SetupValue | undefined;
  error?: string;
  onChange: (value: SetupValue) => void;
}) {
  const label = field.displayName || field.fieldName;
  if (field.fieldType === "single_choice") {
    return (
      <SelectField
        label={label}
        required={field.mandatory}
        placeholder="Choose"
        value={typeof value === "string" ? value : ""}
        options={field.options.map((o) => ({ value: o, label: o }))}
        error={error}
        onChange={(e) => onChange(e.target.value)}
      />
    );
  }
  if (field.fieldType === "multi_choice") {
    const chosen = Array.isArray(value) ? value : [];
    return (
      <fieldset className="ga-audits-setup__group">
        <legend>
          {label}
          {field.mandatory ? " (required)" : ""}
        </legend>
        {field.options.map((o) => (
          <Checkbox
            key={o}
            label={o}
            checked={chosen.includes(o)}
            onChange={(e) => onChange(e.target.checked ? [...chosen, o] : chosen.filter((c) => c !== o))}
          />
        ))}
        {error ? (
          <p className="ga-field__error" role="alert">
            {error}
          </p>
        ) : null}
      </fieldset>
    );
  }
  return (
    <TextField
      label={label}
      required={field.mandatory}
      type={field.fieldType === "number" ? "number" : field.fieldType === "email" ? "email" : "text"}
      value={typeof value === "string" ? value : ""}
      error={error}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}
