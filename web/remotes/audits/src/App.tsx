import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { useCan } from "@getaudits/host-contract";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Route, Routes, useLocation, useParams } from "react-router";
import { ACTIONS } from "./features";
import "./audits.css";

// Each screen is its own chunk, loaded when first opened (005 plan A16).
const AuditsPage = lazy(() => import("./list/AuditsPage").then((m) => ({ default: m.AuditsPage })));
const StartPage = lazy(() => import("./start/StartPage").then((m) => ({ default: m.StartPage })));
const GroupStartPage = lazy(() => import("./start/GroupStartPage").then((m) => ({ default: m.GroupStartPage })));
const GroupRunPage = lazy(() => import("./view/GroupRunPage").then((m) => ({ default: m.GroupRunPage })));
const RunPage = lazy(() => import("./run/RunPage").then((m) => ({ default: m.RunPage })));

/**
 * The module's root path, for example "/audits/". The host mounts the module on a splat route,
 * where React Router resolves relative links against the whole URL, so links are built from it.
 */
export function useModuleRoot(): string {
  const { pathname } = useLocation();
  const rest = useParams()["*"] ?? "";
  const root = rest && pathname.endsWith(rest) ? pathname.slice(0, pathname.length - rest.length) : pathname;
  return root.endsWith("/") ? root : `${root}/`;
}

function Lazy({ children }: { children: ReactNode }) {
  return <Suspense fallback={<Spinner label="Loading" />}>{children}</Suspense>;
}

/** Exposed `./App`: the audits list, and starting, running and viewing audits, under `/audits/*`. */
export default function App() {
  const canView = useCan(ACTIONS.view);
  const canCreate = useCan(ACTIONS.create);
  const root = useModuleRoot();
  if (!canView) {
    return <EmptyState title="No access to audits" description="Ask an administrator for access to audits." />;
  }
  return (
    <Routes>
      <Route
        index
        element={
          <Lazy>
            <AuditsPage root={root} actions={canCreate ? <Link className="ga-button ga-button--primary ga-button--md" to={`${root}start`}>Start audit</Link> : null} />
          </Lazy>
        }
      />
      {canCreate ? (
        <Route
          path="start"
          element={
            <Lazy>
              <StartPage root={root} />
            </Lazy>
          }
        />
      ) : null}
      {canCreate ? (
        <Route
          path="start-group"
          element={
            <Lazy>
              <GroupStartPage root={root} />
            </Lazy>
          }
        />
      ) : null}
      <Route
        path="groups/:groupRef"
        element={
          <Lazy>
            <GroupRunPage root={root} />
          </Lazy>
        }
      />
      <Route
        path=":auditId"
        element={
          <Lazy>
            <RunPage root={root} />
          </Lazy>
        }
      />
      <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to audits</Link>} />} />
    </Routes>
  );
}
