import { useCan } from "@getaudits/host-contract";
import { Button, EmptyState, Spinner, NARROW_QUERY, RowMenu, useMediaQuery } from "@getaudits/ui-kit";
import { lazy, Suspense, useState, type ReactNode } from "react";
import { Link, Route, Routes, useLocation, useParams } from "react-router";
import type { OccurrenceOut } from "./api/generated/schedules/types.gen";
import { ACTIONS } from "./features";
import "./schedules.css";

// Each screen is its own chunk, loaded when first opened (004 plan A13).
const OccurrencesPage = lazy(() =>
  import("./occurrences/OccurrencesPage").then((m) => ({ default: m.OccurrencesPage })),
);
const OccurrencePanel = lazy(() =>
  import("./occurrences/OccurrencePanel").then((m) => ({ default: m.OccurrencePanel })),
);
const ScheduleWizard = lazy(() =>
  import("./wizard/ScheduleWizard").then((m) => ({ default: m.ScheduleWizard })),
);
const ScheduleViewPage = lazy(() =>
  import("./schedules/ScheduleViewPage").then((m) => ({ default: m.ScheduleViewPage })),
);
const ImportPage = lazy(() => import("./import/ImportPage").then((m) => ({ default: m.ImportPage })));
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

/** The occurrence list with a side panel of one occurrence's details and actions (T12). */
function OccurrencesRoute({ root }: { root: string }) {
  const canCreate = useCan(ACTIONS.create);
  const phone = useMediaQuery(NARROW_QUERY);
  // Both are for now and then: on a phone they share one menu beside "New schedule".
  const importLink = canCreate ? <Link to={`${root}import`}>Import schedules</Link> : null;
  const archivedLink = <Link to={`${root}archived`}>Archived schedules</Link>;
  const [open, setOpen] = useState<{ id: string; occurrence?: OccurrenceOut; reload: () => void } | null>(null);
  const [version, setVersion] = useState(0);
  return (
    <>
      <OccurrencesPage
        actions={
          <>
            {phone ? null : importLink}
            {phone ? null : archivedLink}
            {canCreate ? <Link className="ga-button ga-button--primary ga-button--add" to={`${root}new`}>New schedule</Link> : null}
            {phone ? <RowMenu label="More about schedules" items={[importLink, archivedLink].filter(Boolean)} /> : null}
          </>
        }
        rowActions={(occurrence, reload) => (
          <Button variant="ghost" size="sm" aria-label={`Actions for ${occurrence.title}`} onClick={() => setOpen({ id: occurrence.id, occurrence, reload })}>
            Actions
          </Button>
        )}
        onOpenItem={(id, reload) => setOpen({ id, reload })}
        version={version}
      />
      {open ? (
        <Suspense fallback={<Spinner label="Loading" />}>
          <OccurrencePanel
            key={open.id}
            occurrenceId={open.id}
            occurrence={open.occurrence}
            root={root}
            onClose={() => setOpen(null)}
            onChanged={(next) => {
              open.reload();
              setVersion((n) => n + 1);
              setOpen({ id: next.id, occurrence: next, reload: open.reload });
            }}
          />
        </Suspense>
      ) : null}
    </>
  );
}

function ScheduleRoute({ mode, root }: { mode: "view" | "edit" | "clone"; root: string }) {
  const { scheduleId = "" } = useParams();
  if (mode === "view") return <ScheduleViewPage key={scheduleId} scheduleId={scheduleId} root={root} />;
  return <ScheduleWizard key={`${mode}-${scheduleId}`} mode={mode} scheduleId={scheduleId} root={root} />;
}

function SplitRoute({ root }: { root: string }) {
  const { occurrenceId = "" } = useParams();
  return <ScheduleWizard key={`split-${occurrenceId}`} mode="split" occurrenceId={occurrenceId} root={root} />;
}

/** Exposed `./App`: schedule occurrences and their schedules, under `/schedules/*`. */
export default function App() {
  const canView = useCan(ACTIONS.view);
  const canArchive = useCan(ACTIONS.archive);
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
            <OccurrencesRoute root={root} />
          </Lazy>
        }
      />
      <Route
        path="archived"
        element={
          <Lazy>
            <ArchivedSchedulesPage root={root} canRestore={canArchive} actions={<Link data-back to={root}>Back to schedules</Link>} />
          </Lazy>
        }
      />
      <Route
        path="import"
        element={
          <Lazy>
            <ImportPage root={root} />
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
        path="occurrences/:occurrenceId/split"
        element={
          <Lazy>
            <SplitRoute root={root} />
          </Lazy>
        }
      />
      <Route
        path=":scheduleId"
        element={
          <Lazy>
            <ScheduleRoute mode="view" root={root} />
          </Lazy>
        }
      />
      <Route
        path=":scheduleId/edit"
        element={
          <Lazy>
            <ScheduleRoute mode="edit" root={root} />
          </Lazy>
        }
      />
      <Route
        path=":scheduleId/clone"
        element={
          <Lazy>
            <ScheduleRoute mode="clone" root={root} />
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
