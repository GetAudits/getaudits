import { SelectField, TextField } from "@getaudits/ui-kit";
import type { Question } from "../model";
import type { Editing } from "./edit";

type Props = {
  editing: Editing;
  errors: Record<string, string>;
  idPrefix: string;
  onChange: (change: (e: Editing) => void) => void;
};

type Q = Question & Record<string, unknown>;

/** The settings each field type has, as recorded (FR-003-14). */
export function TypeSettings({ editing, errors, idPrefix, onChange }: Props) {
  const q = editing.q as Q;
  const set = (key: string, value: unknown) =>
    onChange((e) => {
      (e.q as Q)[key] = value;
    });
  const num = (key: string, label: string, extra: { step?: string; min?: number; hint?: string } = {}) => (
    <TextField
      id={`${idPrefix}-${key}`}
      label={label}
      type="number"
      step={extra.step ?? "any"}
      min={extra.min}
      hint={extra.hint}
      value={editing.nums[key] ?? ""}
      error={errors[key]}
      onChange={(e) => {
        const value = e.target.value;
        onChange((x) => {
          x.nums[key] = value;
        });
      }}
    />
  );
  const select = (key: string, label: string, options: [string, string][]) => (
    <SelectField
      label={label}
      value={String(q[key] ?? options[0]![0])}
      options={options.map(([value, text]) => ({ value, label: text }))}
      onChange={(e) => set(key, key === "scale" ? Number(e.target.value) : e.target.value)}
    />
  );
  const text = (key: string, label: string, extra: { maxLength?: number; hint?: string } = {}) => (
    <TextField
      id={`${idPrefix}-${key}`}
      label={label}
      hint={extra.hint}
      maxLength={extra.maxLength ?? 200}
      value={String(q[key] ?? "")}
      error={errors[key]}
      onChange={(e) => set(key, e.target.value)}
    />
  );

  switch (q.type) {
    case "datetime":
      return select("mode", "Answer type", [
        ["date", "Date only"],
        ["datetime", "Date and time"],
        ["time", "Time only"],
      ]);
    case "text":
      return (
        <>
          {select("format", "Length", [
            ["short", "Short text"],
            ["long", "Long text"],
          ])}
          {text("defaultText", "Default text", { maxLength: 2000 })}
          {num("maxLength", "Maximum length", { step: "1", min: 1, hint: "From 1 to 10000 characters." })}
        </>
      );
    case "number":
      return (
        <>
          {select("format", "Number format", [
            ["integer", "Whole number"],
            ["decimal", "Decimal"],
            ["currency", "Currency"],
            ["percentage", "Percentage"],
          ])}
          {text("unit", "Unit", { maxLength: 20 })}
          {num("default", "Default value")}
          {num("min", "Minimum")}
          {num("max", "Maximum")}
        </>
      );
    case "email":
      return text("placeholder", "Placeholder");
    case "phone":
      return (
        <>
          {text("placeholder", "Placeholder")}
          {text("countryCode", "Default country code", { maxLength: 5, hint: "For example +44. Leave empty for none." })}
        </>
      );
    case "rating":
      return (
        <>
          {select("style", "Style", [
            ["stars", "Stars"],
            ["faces", "Faces"],
            ["thumbs", "Thumbs"],
            ["numeric", "Numbers"],
            ["hearts", "Hearts"],
          ])}
          {select("scale", "Scale", [
            ["3", "3"],
            ["5", "5"],
            ["10", "10"],
          ])}
          <TextField
            id={`${idPrefix}-labels`}
            label="Labels"
            hint="Optional. Separate with commas, lowest first."
            value={((q.labels as string[] | undefined) ?? []).join(", ")}
            error={errors.labels}
            onChange={(e) => set("labels", e.target.value.split(","))}
          />
        </>
      );
    case "slider":
      return (
        <>
          {num("min", "Minimum")}
          {num("max", "Maximum")}
          {num("step", "Step")}
          {text("unit", "Unit", { maxLength: 20 })}
          {num("default", "Default value")}
        </>
      );
    case "single-choice":
      return select("display", "Show answers as", [
        ["button", "Buttons"],
        ["radio", "Radio buttons"],
      ]);
    case "multiple-choice":
      return (
        <>
          {num("minSelections", "Minimum selections", { step: "1", min: 0 })}
          {num("maxSelections", "Maximum selections", { step: "1", min: 1, hint: "Leave empty for no limit." })}
        </>
      );
    default:
      return null;
  }
}
