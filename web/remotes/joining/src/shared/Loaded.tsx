import { EmptyState, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import type { ReactNode } from "react";
import type { Resource } from "./useResource";

/** What a page shows while its record loads, when it cannot be read, and once it is there. */
export function Loaded<T>({ from, what, children }: { from: Resource<T> & { reload: () => void }; what: string; children: (data: T) => ReactNode }) {
  if (from.data !== undefined) return <>{children(from.data)}</>;
  if (from.status !== "error") return <Spinner label={`Loading ${what}`} />;
  if (from.message === "This record no longer exists.") return <EmptyState title="Not found" description="It may have been opened with an old link." />;
  return <ErrorPanel title={`Could not load ${what}`} message={from.message} onRetry={from.reload} />;
}
