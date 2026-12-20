import { SelectField } from "@getaudits/ui-kit";
import type { LogoOut } from "../api/generated/reports/types.gen";
import type { Placement } from "./settingsModel";

type Value = { logoId: string; placement: Placement } | null;

type Props = {
  label: string;
  logos: LogoOut[];
  value: Value;
  onChange: (value: Value) => void;
  disabled?: boolean;
};

const PLACEMENTS: { value: Placement; label: string }[] = [
  { value: "left", label: "Left" },
  { value: "centre", label: "Centre" },
  { value: "right", label: "Right" },
];

/** One logo slot: which stored logo, if any, and where it sits in the header. */
export function LogoField({ label, logos, value, onChange, disabled }: Props) {
  return (
    <fieldset className="ga-reports-logo-field">
      <legend>{label}</legend>
      <SelectField
        label="Logo"
        value={value?.logoId ?? ""}
        placeholder="No logo"
        options={logos.map((l) => ({ value: l.id, label: l.fileName }))}
        disabled={disabled}
        onChange={(e) => {
          const id = e.currentTarget.value;
          onChange(id ? { logoId: id, placement: value?.placement ?? "left" } : null);
        }}
      />
      <SelectField
        label="Placement"
        value={value?.placement ?? "left"}
        options={PLACEMENTS}
        disabled={disabled || !value}
        onChange={(e) => value && onChange({ ...value, placement: e.currentTarget.value as Placement })}
      />
    </fieldset>
  );
}
