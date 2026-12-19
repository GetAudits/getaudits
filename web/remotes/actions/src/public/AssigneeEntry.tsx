import { Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense } from "react";

const AssigneePage = lazy(() => import("./AssigneePage"));

/**
 * Exposed `./AssigneePage` (006 T16, plan A21): the page for people outside GetAudits. It loads
 * the page as its own chunk, so the module's first load stays within its size budget and signed-in
 * users never download it.
 */
export default function AssigneeEntry() {
  return (
    <Suspense fallback={<Spinner label="Loading" />}>
      <AssigneePage />
    </Suspense>
  );
}
