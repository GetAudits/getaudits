import { Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense } from "react";
import type { JoinPageProps } from "./JoinPage";

const JoinPage = lazy(() => import("./JoinPage"));

/**
 * Exposed `./JoinPage` (033): the page behind the link in an invitation. It loads as its own chunk,
 * so people who are signed in never download it.
 */
export default function JoinEntry(props: JoinPageProps) {
  return (
    <Suspense fallback={<Spinner label="Loading" />}>
      <JoinPage {...props} />
    </Suspense>
  );
}
