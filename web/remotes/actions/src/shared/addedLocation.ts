import type { AddedItem } from "@getaudits/ui-parts/add";

/** A location added from a form, as the pick lists here show one (024). */
export const addedLocation = ({ id, name, detail }: AddedItem) => ({ id, name, code: detail?.code ?? "", companyName: detail?.companyName ?? "" });
