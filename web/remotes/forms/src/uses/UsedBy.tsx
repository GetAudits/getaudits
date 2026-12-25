import { Link } from "react-router";
import { useUses } from "./usesApi";
import { usedBy } from "./usesMap";

/** Before a new version goes out: what already uses the checklist and will get it (FR-028-06). */
export function UsedBy({ checklistId, usesPath }: { checklistId: string; usesPath: string }) {
  const text = usedBy(useUses(checklistId).answers);
  if (!text) return null;
  return (
    <p className="ga-builder__readonly">
      The next version reaches {text}. <Link to={usesPath}>See where it is used</Link>
    </p>
  );
}
