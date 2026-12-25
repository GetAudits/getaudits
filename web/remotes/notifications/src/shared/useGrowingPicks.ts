import type { AddedItem } from "@getaudits/ui-parts/add";
import { useMore } from "@getaudits/ui-parts/add-here";
import type { Picks } from "./picks";

/** The loaded choices plus what was added from this form, so new items can be chosen at once (024). */
export function useGrowingPicks(loaded: Picks) {
  const [locations, addLocation] = useMore(loaded.locations);
  const [checklists, addChecklist] = useMore(loaded.checklists ?? []);
  const [departments, addDepartment] = useMore(loaded.departments);
  const picks: Picks = { ...loaded, locations, checklists: loaded.checklists && checklists, departments };
  const more = {
    location: ({ id, name, detail }: AddedItem) =>
      addLocation({ id, name, code: detail?.code ?? "", companyName: detail?.companyName ?? "" }),
    checklist: ({ id, name, detail }: AddedItem) => addChecklist({ id, name, versionId: detail?.versionId ?? "" }),
    department: ({ id, name }: AddedItem) => addDepartment({ id, name }),
  };
  return { picks, more };
}
