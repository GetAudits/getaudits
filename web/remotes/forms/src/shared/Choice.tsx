import { Tabs as KitTabs, tabPanelProps } from "@getaudits/ui-kit";
import { useId, type ReactNode } from "react";

/** Tabs that switch what one panel shows: the kit tabs (014 T7) with their panel. */
export function Tabs<T extends string>({
  label,
  value,
  options,
  onChange,
  children,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
  children: ReactNode;
}) {
  const base = useId();
  return (
    <>
      <KitTabs
        label={label}
        idPrefix={base}
        tabs={options.map((o) => ({ key: o.value, label: o.label }))}
        value={value}
        onChange={onChange}
      />
      <div {...tabPanelProps(base, value)}>{children}</div>
    </>
  );
}

/** A small set of radio buttons shown as a segmented control. */
export function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className="ga-forms-segmented">
      <legend className="ga-visually-hidden">{label}</legend>
      {options.map((o) => (
        <label key={o.value} className="ga-forms-segmented__option">
          <input type="radio" name={name} value={o.value} checked={o.value === value} onChange={() => onChange(o.value)} />
          <span>{o.label}</span>
        </label>
      ))}
    </fieldset>
  );
}
