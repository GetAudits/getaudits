import type { ChecklistOut } from "./checklistsApi";

const plural = (n: number, one: string, many: string) => `${n} ${n === 1 ? one : many}`;

export function countsText(c: Pick<ChecklistOut, "questionCount" | "sectionCount">): string {
  return `${plural(c.questionCount, "question", "questions")}, ${plural(c.sectionCount, "section", "sections")}`;
}

/** The browser's zone: checklists are tenant-wide, with no location to take a zone from. */
export const LOCAL_ZONE = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
