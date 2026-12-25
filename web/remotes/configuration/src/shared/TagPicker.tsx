import { useHost } from "@getaudits/host-contract";
import { TagField, type TagFieldProps } from "@getaudits/ui-kit";
import { AddHere } from "@getaudits/ui-parts/add-here";
import { useState } from "react";
import { useTagOptions } from "./useTagOptions";

type Props = Omit<TagFieldProps, "options" | "action">;

/** Tags from the catalogue, with a way to add one that is missing without leaving the form (024). */
export function TagPicker({ hint, ...field }: Props) {
  const host = useHost();
  const catalogue = useTagOptions();
  const [added, setAdded] = useState<string[]>([]);
  return (
    <TagField
      {...field}
      hint={catalogue.hint ?? hint}
      options={[...catalogue.options, ...added.filter((t) => !catalogue.options.includes(t))]}
      action={(typed) => (
        <AddHere
          host={host}
          kind="tag"
          typed={typed}
          load={() => import("../add/AddTag")}
          onAdded={(item) => {
            setAdded((list) => [...list, item.name]);
            field.onChange([...field.value, item.name]);
          }}
        />
      )}
    />
  );
}
