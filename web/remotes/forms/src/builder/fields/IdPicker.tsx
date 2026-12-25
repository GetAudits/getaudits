import { TagField, type TagFieldProps } from "@getaudits/ui-kit";

export type Named = { id: string; label: string };

/**
 * Pick some of a list of named things by typing their names (the kit's TagField limited to the
 * list); the value is their ids. Names that repeat, in any case, get a number so each stays distinct.
 */
export function IdPicker({
  label,
  hint,
  items,
  value,
  onChange,
  max,
  disabled,
  action,
}: {
  label: string;
  hint?: string;
  items: Named[];
  value: string[];
  onChange: (ids: string[]) => void;
  max: number;
  disabled?: boolean;
  action?: TagFieldProps["action"];
}) {
  // Names are matched without case, so each must be unique without case too: a repeat gets the
  // next free number, even when a real name already reads like "Ann (2)".
  const used = new Set<string>();
  const labelled = items.map((item) => {
    let label = item.label;
    for (let n = 2; used.has(label.toLowerCase()); n += 1) label = `${item.label} (${n})`;
    used.add(label.toLowerCase());
    return { id: item.id, label };
  });
  const byId = new Map(labelled.map((i) => [i.id, i.label]));
  const byLabel = new Map(labelled.map((i) => [i.label.toLowerCase(), i.id]));
  return (
    <TagField
      label={label}
      hint={hint}
      maxTags={max}
      disabled={disabled}
      action={action}
      options={labelled.map((i) => i.label)}
      value={value.map((id) => byId.get(id) ?? "Removed")}
      onChange={(labels) =>
        onChange(labels.map((l) => byLabel.get(l.toLowerCase())).filter((id): id is string => id !== undefined))
      }
    />
  );
}
