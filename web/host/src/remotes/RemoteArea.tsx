import { useHost, type RemoteEntry } from "@getaudits/host-contract";
import { ErrorPanel, Spinner } from "@getaudits/ui-kit";
import { Suspense, lazy, useMemo, useState, type ComponentType } from "react";
import { Navigate, useLocation } from "react-router";
import { remoteAllowed, remoteForPath } from "../menu/menu";
import { NotFoundPage } from "../shell/pages";
import type { RemoteLoader } from "./loader";
import { RemoteBoundary } from "./RemoteBoundary";
import { useRemotes } from "./RemotesProvider";

function RemoteView({ remote, loader }: { remote: RemoteEntry; loader: RemoteLoader }) {
  const [attempt, setAttempt] = useState(0);
  // A new lazy component per attempt (and per version), so "Try again" loads the remote afresh.
  const App = useMemo<ComponentType>(
    () => lazy(() => loader.load(remote.name)),
    [loader, remote.name, remote.version, attempt],
  );
  return (
    <RemoteBoundary label={remote.label} onRetry={() => setAttempt((a) => a + 1)}>
      <Suspense fallback={<Spinner label={`Loading ${remote.label}`} />}>
        <App />
      </Suspense>
    </RemoteBoundary>
  );
}

/**
 * Route `/:remote/*`: finds the remote by path, applies the route guard, and renders it inside
 * its error boundary. Unknown paths are "not found"; remotes the user may not open go to
 * `/not-allowed` (AC-001-02).
 */
export function RemoteArea() {
  const { state, loader, reload } = useRemotes();
  const { entitlement, session } = useHost();
  const { pathname } = useLocation();

  if (state.status === "loading") return <Spinner label="Loading modules" />;
  if (state.status === "error") {
    return (
      <ErrorPanel
        title="Modules could not be loaded"
        message={state.message}
        onRetry={reload}
      />
    );
  }
  const remote = remoteForPath(state.manifest, pathname);
  if (!remote) return <NotFoundPage />;
  if (!remoteAllowed(remote, entitlement, session.licenceType)) return <Navigate to="/not-allowed" replace />;
  return <RemoteView key={remote.name} remote={remote} loader={loader} />;
}
