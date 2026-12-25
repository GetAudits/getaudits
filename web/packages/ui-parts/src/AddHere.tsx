import { useState, type ReactNode } from "react";
import { useAddInPlace, type AddedItem, type ModuleLoader } from "./useAddInPlace";

/**
 * Everything that can be added from another screen, in one place (024 plan A7). A new kind is one
 * row here plus its dialog; every form then offers it with one `AddHere`.
 */
export const ADDABLE = {
  location: { remote: "configuration", exposed: "AddLocation", noun: "location", needs: ["location:portal:create"] },
  checklist: { remote: "forms", exposed: "AddChecklist", noun: "checklist", needs: ["checklist:portal:create", "checklist:portal:edit"] },
  department: { remote: "configuration", exposed: "AddDepartment", noun: "department", needs: ["department:portal:create"] },
  tag: { remote: "configuration", exposed: "AddTag", noun: "tag", needs: ["tag:portal:create"] },
  customField: { remote: "configuration", exposed: "AddCustomField", noun: "custom field", needs: ["custom_field:portal:create"] },
  hierarchyNode: { remote: "configuration", exposed: "AddNode", noun: "hierarchy node", needs: ["hierarchy_node:portal:create"] },
  hierarchyType: { remote: "configuration", exposed: "AddType", noun: "type", needs: ["hierarchy_node:portal:create"] },
} as const satisfies Record<string, { remote: string; exposed: string; noun: string; needs: readonly string[] }>;

export type AddableKind = keyof typeof ADDABLE;

/** The part of the host this reads. The server checks the permission again on saving. */
type AddHost = ModuleLoader & { entitlement: { policies: Record<string, { actionScopes: object }> } };

export type AddHereProps = {
  host: AddHost;
  kind: AddableKind;
  /** What the person typed that is not in the list yet; it becomes the new item's starting name. */
  typed?: string;
  /** More starting values for the dialog. */
  props?: Record<string, unknown>;
  /** Loads the dialog itself, inside the module that owns it. */
  load?: () => Promise<{ default: unknown }>;
  onAdded: (item: AddedItem) => void;
};

/** An add button with its dialog. Shows nothing to someone who may not create this kind of item. */
export function AddHere({ host, kind, typed, props, load, onAdded }: AddHereProps): ReactNode {
  const { remote, exposed, noun, needs } = ADDABLE[kind];
  const granted = Object.values(host.entitlement.policies);
  const add = useAddInPlace(host, {
    allowed: needs.every((action) => granted.some((p) => action in p.actionScopes)),
    remote,
    exposed,
    load,
    label: typed ? `Add ${noun} "${typed}"` : `Add ${noun}`,
    props: typed ? { ...props, initialName: typed } : props,
    onAdded,
  });
  return (
    <>
      {add.button}
      {add.dialog}
    </>
  );
}

/** A loaded list plus what was added from this screen, so a new item can be chosen at once. */
export function useMore<T extends { id: string }>(list: readonly T[]): [T[], (item: T) => void] {
  const [more, setMore] = useState<T[]>([]);
  const known = new Set(list.map((item) => item.id));
  return [[...list, ...more.filter((item) => !known.has(item.id))], (item) => setMore((m) => [...m, item])];
}
