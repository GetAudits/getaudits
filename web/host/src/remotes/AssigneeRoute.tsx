import { BrandMark, Copyright, EmptyState, ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { Centered } from "../shell/Centered";
import { Suspense, lazy, useMemo, useState, type ComponentType } from "react";
import { RemoteBoundary } from "./RemoteBoundary";
import { useRemotes } from "./RemotesProvider";

/** The remote and exposed module the public page comes from (006 plan A21, A29). */
export const ASSIGNEE_REMOTE = "actions";
export const ASSIGNEE_MODULE = "AssigneePage";

/**
 * Route `/assignee`, outside sign-in: the actions remote's page for people outside GetAudits who
 * were assigned an action by email. The host gives it no session and no host API; the page signs
 * in with its own emailed code and calls only the actions service's public endpoints.
 */
export function AssigneeRoute() {
  const { state, loader, reload } = useRemotes();
  const [attempt, setAttempt] = useState(0);
  const listed = state.status === "ready" && state.manifest.remotes.some((r) => r.name === ASSIGNEE_REMOTE);
  const Page = useMemo<ComponentType | null>(
    () =>
      listed
        ? lazy(async () => {
            const mod = await loader.loadExposed(ASSIGNEE_REMOTE, ASSIGNEE_MODULE);
            if (typeof mod.default !== "function") throw new Error("The assignee page is not available");
            return { default: mod.default as ComponentType };
          })
        : null,
    [listed, loader, attempt],
  );

  if (state.status === "loading") return <Spinner label="Loading" />;
  if (state.status === "error") {
    return (
      <Centered>
        <ErrorPanel title="This page could not be loaded" message={state.message} onRetry={reload} />
      </Centered>
    );
  }
  if (!Page) {
    return (
      <Centered>
        <EmptyState title="This page is not available" description="Ask the person who assigned the action to send the link again." />
      </Centered>
    );
  }
  return (
    <div className="ga-public">
      <header className="ga-header">
        <BrandMark />
      </header>
      <RemoteBoundary label="Your actions" onRetry={() => setAttempt((a) => a + 1)}>
        <Suspense fallback={<Spinner label="Loading" />}>
          <Page />
        </Suspense>
      </RemoteBoundary>
      <footer className="ga-footer">
        <Copyright />
      </footer>
    </div>
  );
}
