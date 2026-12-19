import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, Route, Routes, useLocation, useParams } from "react-router";
import { ACTIONS } from "./features";
import "./schedules.css";

// Each screen is its own chunk, loaded when first opened (004 plan A13).
const OccurrencesPage = lazy(() =>
  import("./occurrences/OccurrencesPage").then((m) => ({ default: m.OccurrencesPage })),
);
const ScheduleWizard = lazy(() =>
  import("./wizard/ScheduleWizard").then((m) => ({ default: m.ScheduleWizard })),
);
const ArchivedSchedulesPage = lazy(() =>
  import("./schedules/ArchivedSchedulesPage").then((m) => ({ default: m.ArchivedSchedulesPage })),
);

/**
 * The module's root path, for example "/schedules/". The host mounts the module on a splat route,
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

function EditRoute({ mode, root }: { mode: "edit" | "clone"; root: string }) {
  const { scheduleId } = useParams();
  return <ScheduleWizard key={`${mode}-${scheduleId}`} mode={mode} scheduleId={scheduleId} root={root} />;
}

/** Exposed `./App`: schedule occurrences and their schedules, under `/schedules/*`. */
export default function App() {
  const canView = useCan(ACTIONS.view);
  const canCreate = useCan(ACTIONS.create);
  const root = useModuleRoot();
  if (!canView) {
    return <EmptyState title="No access to schedules" description="Ask an administrator for access to schedules." />;
  }
  return (
    <Routes>
      <Route
        index
        element={
          <Lazy>
            <OccurrencesPage
              actions={
                <>
                  {canCreate ? <Link to={`${root}new`}>New schedule</Link> : null}
                  <Link to={`${root}archived`}>Archived schedules</Link>
                </>
              }
            />
          </Lazy>
        }
      />
      <Route
        path="archived"
        element={
          <Lazy>
            <ArchivedSchedulesPage actions={<Link to={root}>Back to schedules</Link>} />
          </Lazy>
        }
      />
      <Route
        path="new"
        element={
          <Lazy>
            <ScheduleWizard mode="new" root={root} />
          </Lazy>
        }
      />
      <Route
        path=":scheduleId/edit"
        element={
          <Lazy>
            <EditRoute mode="edit" root={root} />
          </Lazy>
        }
      />
      <Route
        path=":scheduleId/clone"
        element={
          <Lazy>
            <EditRoute mode="clone" root={root} />
          </Lazy>
        }
      />
      <Route
        path="*"
        element={<EmptyState title="Page not found" action={<Link to={root}>Go to schedules</Link>} />}
      />
    </Routes>
  );
}
