import { TagField } from "@getaudits/ui-kit";

export type Named = { id: string; label: string };

/**
 * Pick some of a list of named things by typing their names (the kit's TagField limited to the
 * list); the value is their ids. Names that repeat get a number so each stays distinct.
 */
export function IdPicker({
  label,
  hint,
  items,
  value,
  onChange,
  max,
  disabled,
}: {
  label: string;
  hint?: string;
  items: Named[];
  value: string[];
  onChange: (ids: string[]) => void;
  max: number;
  disabled?: boolean;
}) {
  const seen = new Map<string, number>();
  const labelled = items.map((item) => {
    const n = (seen.get(item.label) ?? 0) + 1;
    seen.set(item.label, n);
    return { id: item.id, label: n > 1 ? `${item.label} (${n})` : item.label };
  });
  const byId = new Map(labelled.map((i) => [i.id, i.label]));
  const byLabel = new Map(labelled.map((i) => [i.label.toLowerCase(), i.id]));
  return (
    <TagField
      label={label}
      hint={hint}
      maxTags={max}
      disabled={disabled}
      options={labelled.map((i) => i.label)}
      value={value.map((id) => byId.get(id) ?? "Removed")}
      onChange={(labels) =>
        onChange(labels.map((l) => byLabel.get(l.toLowerCase())).filter((id): id is string => id !== undefined))
      }
    />
  );
}
