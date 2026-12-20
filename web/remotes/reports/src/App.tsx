import { useCan } from "@getaudits/host-contract";
import { EmptyState, Spinner } from "@getaudits/ui-kit";
import { lazy, Suspense, type ReactNode } from "react";
import { Link, NavLink, Route, Routes, useLocation, useParams } from "react-router";
import { REPORTS } from "./features";
import "./reports.css";

// Each screen is its own chunk, loaded when first opened (006 plan A25).
const SummaryPage = lazy(() => import("./summary/SummaryPage").then((m) => ({ default: m.SummaryPage })));
const ReportPage = lazy(() => import("./report/ReportPage").then((m) => ({ default: m.ReportPage })));
const SettingsPage = lazy(() => import("./settings/SettingsPage").then((m) => ({ default: m.SettingsPage })));

/**
 * The module's root path, for example "/reports/". The host mounts the module on a splat route,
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

/** Exposed `./App`: summary reports, the report of one audit and report settings, under `/reports/*`. */
export default function App() {
  const canView = useCan(REPORTS.view);
  const canEdit = useCan(REPORTS.edit);
  const root = useModuleRoot();
  if (!canView) {
    return <EmptyState title="No access to reports" description="Ask an administrator for access to reports." />;
  }
  return (
    <>
      <nav aria-label="Reports" className="ga-subnav">
        <NavLink end to={root} className="ga-subnav__link">
          Summary reports
        </NavLink>
        <NavLink to={`${root}settings`} className="ga-subnav__link">
          {canEdit ? "Report settings" : "Report settings (view)"}
        </NavLink>
      </nav>
      <Routes>
        <Route index element={<Lazy><SummaryPage /></Lazy>} />
        <Route path="settings" element={<Lazy><SettingsPage /></Lazy>} />
        <Route path=":auditId" element={<Lazy><ReportPage root={root} /></Lazy>} />
        <Route path="*" element={<EmptyState title="Page not found" action={<Link to={root}>Go to summary reports</Link>} />} />
      </Routes>
    </>
  );
}
